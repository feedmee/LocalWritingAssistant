"""Safe file boundaries for the integrated local report corrector."""

from dataclasses import dataclass
import contextlib
import datetime
import io
import os
import pathlib
import tempfile
import zipfile

from i18n import t


MAX_DOCX_BYTES = 100 * 1024 * 1024
MAX_UNPACKED_BYTES = 512 * 1024 * 1024
MAX_ZIP_MEMBERS = 10_000


class ReportError(Exception):
    pass


@dataclass(frozen=True)
class OutputPaths:
    corrected: pathlib.Path
    diff_html: pathlib.Path
    diff_txt: pathlib.Path
    correction_log: pathlib.Path
    contradictions: pathlib.Path
    analysis_html: pathlib.Path
    analysis_summary: pathlib.Path
    analysis_data: pathlib.Path

    def for_mode(self, mode):
        groups = {
            "correct": (self.corrected, self.diff_html, self.diff_txt,
                        self.correction_log),
            "contradictions": (self.contradictions,),
            "both": (self.corrected, self.diff_html, self.diff_txt,
                     self.correction_log, self.contradictions),
            "analyze": (self.analysis_html, self.analysis_summary,
                        self.analysis_data),
        }
        try:
            return groups[mode]
        except KeyError:
            raise ReportError(t("Unknown report operation.")) from None


@dataclass(frozen=True)
class ReportRunOptions:
    files: tuple[str, ...]
    ai_mode: str = "auto"
    operation: str = "both"
    crossref: bool = False

    def __post_init__(self):
        object.__setattr__(self, "files", tuple(str(path) for path in self.files))
        if not self.files:
            raise ReportError(t("Select at least one DOCX file."))
        if self.ai_mode not in ("online", "local", "auto"):
            raise ReportError(t("Unknown AI mode."))
        if self.operation not in ("correct", "contradictions", "both", "analyze"):
            raise ReportError(t("Unknown report operation."))


@dataclass(frozen=True)
class ReportFileResult:
    source: str
    status: str
    outputs: tuple[str, ...] = ()
    error: str = ""


@dataclass(frozen=True)
class ReportRunResult:
    status: str
    files: tuple[ReportFileResult, ...]

    @property
    def outputs(self):
        return tuple(path for item in self.files for path in item.outputs)

    def as_dict(self):
        return {
            "status": self.status,
            "outputs": list(self.outputs),
            "files": [
                {"source": item.source, "status": item.status,
                 "outputs": list(item.outputs), "error": item.error}
                for item in self.files
            ],
        }


def _candidate(source, version):
    marker = "" if version == 1 else f"_v{version}"
    stem = source.stem
    parent = source.parent
    return OutputPaths(
        parent / f"{stem}_duzeltilmis{marker}.docx",
        parent / f"{stem}_diff{marker}.html",
        parent / f"{stem}_diff{marker}.txt",
        parent / f"{stem}_duzeltme_logu{marker}.txt",
        parent / f"{stem}_celiskiler{marker}.txt",
        parent / f"{stem}_analiz{marker}.html",
        parent / f"{stem}_analiz_ozet{marker}.txt",
        parent / f"{stem}_analiz_data{marker}.json",
    )


def output_paths(source, mode):
    source = pathlib.Path(source).resolve()
    for version in range(1, 100_000):
        candidate = _candidate(source, version)
        if not any(path.exists() for path in candidate.for_mode(mode)):
            return candidate
    raise ReportError(t("No free output name was found for the new version."))


def validate_docx(path):
    path = pathlib.Path(path)
    if path.suffix.lower() != ".docx" or not path.is_file():
        raise ReportError(t("Select a valid DOCX file."))
    if path.stat().st_size > MAX_DOCX_BYTES:
        raise ReportError(t("The DOCX file exceeds 100 MiB."))
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > MAX_ZIP_MEMBERS:
                raise ReportError(t("The DOCX contains too many ZIP members."))
            total = 0
            names = set()
            for item in members:
                member = pathlib.PurePosixPath(item.filename.replace("\\", "/"))
                if member.is_absolute() or ".." in member.parts:
                    raise ReportError(t("The DOCX contains an unsafe ZIP path."))
                total += item.file_size
                if total > MAX_UNPACKED_BYTES:
                    raise ReportError(t("The DOCX expands beyond 512 MiB."))
                names.add(item.filename.replace("\\", "/"))
            required = {"[Content_Types].xml", "word/document.xml"}
            if not required.issubset(names):
                raise ReportError(t("The DOCX package is missing required Word parts."))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ReportError(t("The DOCX package could not be read.")) from exc


class _LineWriter(io.TextIOBase):
    def __init__(self, callback):
        self.callback = callback
        self.buffer = ""

    def write(self, value):
        self.buffer += value
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            if line:
                self.callback(line)
        return len(value)

    def flush(self):
        if self.buffer:
            self.callback(self.buffer)
            self.buffer = ""


def _publish(files):
    published = []
    try:
        for temporary, destination in files:
            if not temporary.exists():
                continue
            try:
                os.link(temporary, destination)
            except FileExistsError:
                raise ReportError(t(
                    "The output name was taken during the operation; the existing "
                    "file was preserved."
                ))
            published.append(destination)
        return published
    except Exception:
        for path in published:
            path.unlink(missing_ok=True)
        raise


def _save_correction_log(corrections, path):
    with open(path, "w", encoding="utf-8") as output:
        output.write("METİN DÜZELTME RAPORU\n")
        output.write(f"Tarih: {datetime.datetime.now():%Y-%m-%d %H:%M}\n")
        output.write("=" * 60 + "\n\n")
        output.write(f"Toplam {len(corrections)} düzeltme yapıldı.\n\n")
        for index, item in enumerate(corrections, 1):
            output.write(
                f"[{index}] Konum: {item.get('location', '')} - "
                f"Paragraf #{item.get('id', '')}\n"
                f"  ÖNCE: {item.get('original', '')[:200]}\n"
                f"  SONRA: {item.get('corrected', '')[:200]}\n\n"
            )


def _run_one(source, mode, crossref=False, should_stop=None, on_status=None):
    """Process one DOCX and publish completed outputs beside it."""
    from report_corrector.agents import (
        ai_backend, contradiction_checker_agent, diff_reporter,
        report_analyzer_agent, text_corrector_agent,
    )

    source = pathlib.Path(source).resolve()
    validate_docx(source)
    selected = output_paths(source, mode)
    should_stop = should_stop or (lambda: False)
    status = on_status or (lambda _message: None)
    with tempfile.TemporaryDirectory(prefix=".lwa-report-", dir=source.parent) as folder:
        work = pathlib.Path(folder)
        stem = source.stem
        corrected = work / f"{stem}_duzeltilmis.docx"
        correction_log = work / f"{stem}_duzeltme_logu.txt"
        contradictions = work / f"{stem}_celiskiler.txt"
        analysis = work / f"{stem}_analiz.html"
        generated = []
        writer = _LineWriter(status)
        with contextlib.redirect_stdout(writer):
            if mode in ("correct", "both"):
                result = text_corrector_agent.run(
                    str(source), str(corrected), "2", crossref=crossref)
                corrections = result.get("corrections", []) if result else []
                crossrefs = ((result or {}).get("crossrefs", {}) or {}).get("details", [])
                if corrections:
                    _save_correction_log(corrections, correction_log)
                if corrections or crossrefs:
                    diff_reporter.generate_diff_report(
                        corrections, str(corrected), crossrefs=crossrefs)
                generated.extend([
                    (corrected, selected.corrected),
                    (work / f"{stem}_diff.html", selected.diff_html),
                    (work / f"{stem}_diff.txt", selected.diff_txt),
                    (correction_log, selected.correction_log),
                ])
            if mode in ("contradictions", "both"):
                check_source = corrected if corrected.exists() else source
                contradiction_checker_agent.run(
                    str(check_source), str(contradictions), "2")
                generated.append((contradictions, selected.contradictions))
            if mode == "analyze":
                report_analyzer_agent.run(str(source), str(analysis), "2")
                generated.extend([
                    (analysis, selected.analysis_html),
                    (work / f"{stem}_analiz_ozet.txt", selected.analysis_summary),
                    (work / f"{stem}_analiz_data.json", selected.analysis_data),
                ])
        writer.flush()
        if should_stop():
            return {"status": "stopped", "outputs": []}
        published = _publish(generated)
        if not published:
            raise ReportError(t("The report engine produced no completed output."))
        return {"status": "ok", "outputs": [str(path) for path in published]}


def run_reports(options, *, api_key="", should_stop=None, on_progress=None):
    """Run documents sequentially and preserve each document's outcome."""
    from report_corrector.agents import ai_backend

    if not isinstance(options, ReportRunOptions):
        raise TypeError("options must be ReportRunOptions")
    should_stop = should_stop or (lambda: False)
    progress = on_progress or (lambda _message: None)
    ai_backend.configure(should_stop, ai_mode=options.ai_mode, api_key=api_key)
    results = []
    for index, source in enumerate(options.files, 1):
        if should_stop():
            break
        progress(f"[{index}/{len(options.files)}] {pathlib.Path(source).name}")
        try:
            value = _run_one(
                source, options.operation, crossref=options.crossref,
                should_stop=should_stop, on_status=progress)
            item = ReportFileResult(
                source=str(source), status=value.get("status", "failed"),
                outputs=tuple(value.get("outputs", ())))
        except Exception as exc:
            message = str(exc).splitlines()[0] or exc.__class__.__name__
            progress(f"Hata: {message}")
            item = ReportFileResult(source=str(source), status="failed", error=message)
        results.append(item)
        if item.status == "stopped" or should_stop():
            break

    if should_stop() or any(item.status == "stopped" for item in results):
        overall = "stopped"
    elif results and all(item.status == "ok" for item in results):
        overall = "ok"
    elif results and all(item.status == "failed" for item in results):
        overall = "failed"
    else:
        overall = "partial"
    return ReportRunResult(status=overall, files=tuple(results))


def run_report(source, mode, crossref=False, should_stop=None, on_status=None):
    """Backward-compatible single-file local entry point."""
    options = ReportRunOptions(
        files=(str(source),), ai_mode="local", operation=mode,
        crossref=crossref)
    return run_reports(
        options, should_stop=should_stop, on_progress=on_status).as_dict()
