"""Copy exact source text through $source references from a document snapshot.

This is transcription support, not source authentication or accounting inference.
The operator still chooses the relevant source, field and effective period.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re


CATALOG = "source-text.json"
MAX_TEXT = 4 * 1024 * 1024
TOKEN = re.compile(r"\w+(?:[./-]\w+)*")


class SourceTextIdError(ValueError):
    """Unknown local text selector with bounded actual choices; never a fact guess."""
    def __init__(self, snapshot, requested):
        super().__init__('Unknown source text ID; document ordinals and text IDs are distinct')
        ordinal = re.fullmatch(r's?([1-9][0-9]*)(?:-[a-z0-9-]+)?', requested) if isinstance(requested, str) else None
        prefix = 's' + ordinal[1] + '-' if ordinal else None
        keys = [key for key in snapshot['texts'] if not prefix or key.startswith(prefix)]
        if not keys:
            keys = list(snapshot['texts'])
        self.choices = [key for key in keys if re.fullmatch(r's[1-9][0-9]*-(?:embedded|text|ocr-[1-9][0-9]*)', key)][:12]
        self.truncated = len(keys) > len(self.choices)


class SourceSelectorSyntaxError(ValueError):
    """Malformed selector grammar, distinct from absent/ambiguous source facts."""


class SourceSelectionError(ValueError):
    """Exact source content did not match; offer inspection, never a guessed value."""
    def __init__(self, reason, text_id, line):
        super().__init__(reason)
        self.recovery_argv = ['eisledger-odoo', 'inspect', '--source', text_id,
                              '--first', str(line), '--limit', '1', '--tokens']


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inside(root: Path, name: str) -> Path:
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Source path is outside its retained root")
    return path


def snapshot_sources(manifest: Path, workspace: Path) -> dict:
    """Called before Codex. Retained in wrapper memory; agent file is convenience."""
    records = json.loads(manifest.read_text())["attachments"]
    texts = {}
    for index, record in enumerate(records, 1):
        if record["status"] not in {"processed", "partial"}:
            continue
        source = _inside(workspace, record["source_path"])
        if _digest(source) != record["sha256"]:
            raise ValueError("Source changed after document extraction")
        candidates = [("embedded", record.get("embedded_text_path"), None)]
        candidates += [("text", record.get("plain_text_path"), None)]
        candidates += [(f"ocr-{page}", name, page) for page, name in
                       enumerate(record.get("ocr_text_paths", []), 1)]
        for channel, name, page in candidates:
            if not name:
                continue
            path = _inside(manifest.parent / "document-extraction", name)
            if path.stat().st_size > MAX_TEXT:
                raise ValueError("Extracted source text exceeds limit")
            payload = path.read_bytes()
            # OCR filenames carry actual page numbers even when an earlier page failed.
            if channel.startswith("ocr-"):
                match = re.search(r"page-(\d+)", path.name)
                page = int(match[1]) if match else page
            texts[f"s{index}-{channel}"] = {
                "source_path": record["source_path"], "source_sha256": record["sha256"],
                "text_path": str(path), "text_sha256": hashlib.sha256(payload).hexdigest(),
                "page": page, "channel": channel, "lines": payload.decode("utf-8").splitlines(),
            }
    return {"version": 1, "texts": texts}


def save_catalog(snapshot: dict, directory: Path) -> None:
    fd = os.open(directory / CATALOG, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(snapshot, out, ensure_ascii=False)


def load_catalog(directory: Path, workspace: Path) -> dict:
    snapshot = json.loads((directory / CATALOG).read_text())
    # CLI checks files too. The wrapper never reloads this agent-writable catalog.
    for item in snapshot["texts"].values():
        source = _inside(workspace, item["source_path"])
        text = _inside(directory / "document-extraction", item["text_path"])
        if (_digest(source) != item["source_sha256"] or
                _digest(text) != item["text_sha256"] or
                text.read_text().splitlines() != item["lines"]):
            raise ValueError("Source text or attachment changed; no RPC made")
    return snapshot


def select(snapshot: dict, spec: dict | str) -> str:
    # Returned token handles avoid making the model count character offsets.
    # Span references remain available for identifiers containing spaces/symbols.
    if isinstance(spec, str):
        literal = re.fullmatch(r'([^:]+):L([1-9][0-9]*):C([0-9]+)-([1-9][0-9]*)', spec)
        if literal:
            return select(snapshot, {'text':literal[1], 'line':int(literal[2]), 'start':int(literal[3]), 'end':int(literal[4])})
        match = re.fullmatch(r"([^:]+):L([1-9][0-9]*):T([1-9][0-9]*)", spec)
        if not match:
            raise SourceSelectorSyntaxError("Invalid source token handle; copy a source-text reference")
        try:
            line = snapshot["texts"][match[1]]["lines"][int(match[2]) - 1]
            token = list(TOKEN.finditer(line))[int(match[3]) - 1]
        except (KeyError, IndexError, ValueError):
            raise ValueError("Source token handle is outside retained text") from None
        spec = {"text": match[1], "line": int(match[2]), "start": token.start(), "end": token.end()}
    # Whole-line text is transcription, not an identifier. Preserve layout bytes
    # rather than trimming or substituting a description to satisfy ID rules.
    full_line = isinstance(spec, dict) and set(spec) == {'text', 'line'}
    if isinstance(spec,dict) and set(spec)=={'text','line','separator','column'}:
        if (not isinstance(spec['text'],str) or type(spec['line']) is not int or type(spec['column']) is not int
                or not 1<=spec['column']<=128 or not isinstance(spec['separator'],str) or not 1<=len(spec['separator'])<=32):
            raise SourceSelectorSyntaxError('Exact column selection needs text,line,literal separator,one-based column')
        try:
            lines=snapshot['texts'][spec['text']]['lines']
            if not 1<=spec['line']<=len(lines):raise ValueError('Source line outside retained text')
            line=lines[spec['line']-1];parts=line.split(spec['separator'])
            if len(parts)==1 or spec['column']>len(parts):raise ValueError('Selected source column absent; no value inferred')
            start=sum(len(part)+len(spec['separator']) for part in parts[:spec['column']-1])
            spec={'text':spec['text'],'line':spec['line'],'start':start,'end':start+len(parts[spec['column']-1])}
        except (KeyError,TypeError):raise ValueError('Unknown source text reference') from None
    if isinstance(spec,dict) and set(spec)=={'text','line'}:
        if not isinstance(spec['text'],str) or type(spec['line']) is not int:
            raise SourceSelectorSyntaxError('Exact full-line selection needs text and one-based line')
        try:
            lines=snapshot['texts'][spec['text']]['lines']
            if not 1<=spec['line']<=len(lines):raise ValueError('Source line outside retained text')
            spec={**spec,'start':0,'end':len(lines[spec['line']-1])}
        except (KeyError,TypeError):raise ValueError('Unknown source text reference') from None
    if isinstance(spec,dict) and 'after' in spec:
        if (not {'text','line','after'}<=set(spec) or set(spec)-{'text','line','after','before'}
                or not isinstance(spec['text'],str) or type(spec['line']) is not int
                or not isinstance(spec['after'],str) or not spec['after']
                or 'before' in spec and (not isinstance(spec['before'],str) or not spec['before'])):
            raise SourceSelectorSyntaxError('Source delimiter selection needs text,line,after and optional before literal')
        try:
            lines=snapshot['texts'][spec['text']]['lines']
            if not 1<=spec['line']<=len(lines):
                raise ValueError('Source line is outside retained text')
            line=lines[spec['line']-1]
        except (KeyError,TypeError):
            raise ValueError('Unknown source text reference') from None
        if line.count(spec['after'])!=1:
            raise SourceSelectionError('Source prefix absent or ambiguous; no value inferred', spec['text'], spec['line'])
        start=line.index(spec['after'])+len(spec['after'])
        end=len(line)
        if 'before' in spec:
            suffix=line[start:]
            if suffix.count(spec['before'])!=1:
                raise SourceSelectionError('Source suffix absent or ambiguous; no value inferred', spec['text'], spec['line'])
            end=start+suffix.index(spec['before'])
        spec={'text':spec['text'],'line':spec['line'],'start':start,'end':end}
    if (not isinstance(spec, dict) or set(spec) != {"text", "line", "start", "end"}
            or not isinstance(spec["text"], str)
            or any(type(spec[k]) is not int for k in ("line", "start", "end"))):
        raise SourceSelectorSyntaxError("$source requires text, one-based line and zero-based start/end offsets")
    try:
        lines = snapshot["texts"][spec["text"]]["lines"]
        if not 1 <= spec["line"] <= len(lines):
            raise ValueError("Source line is outside the retained text")
        line = lines[spec["line"] - 1]
        if not 0 <= spec["start"] < spec["end"] <= len(line):
            raise ValueError("Source offsets are outside the selected line")
        value = line[spec["start"]:spec["end"]]
    except (KeyError, TypeError):
        raise ValueError("Unknown source text reference") from None
    if full_line:
        if len(value.encode('utf-8')) > 4096 or not value.strip():
            raise ValueError('Select a nonblank source text line of at most 4KiB')
        return value
    if len(value) > 256 or not value.strip() or value != value.strip():
        raise ValueError("Select a bounded nonblank identifier without surrounding whitespace")
    return value


def resolve_sources(value, snapshot: dict):
    if isinstance(value, dict):
        if "$source" in value:
            if set(value) != {"$source"}:
                raise SourceSelectorSyntaxError("A $source reference cannot contain other keys")
            return select(snapshot, value["$source"])
        return {k: resolve_sources(v, snapshot) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_sources(v, snapshot) for v in value]
    return value


def resolve_work_sources(value, snapshot: dict):
    """Add bounded field location to local work errors, without source contents."""
    def walk(node, pointer=''):
        if isinstance(node, dict):
            if '$source' in node:
                try:
                    if set(node) == {'$source', '$as'} and node['$as'] == 'number':
                        from .workbench_commands import _number
                        return _number(select(snapshot, node['$source']))
                    return resolve_sources(node, snapshot)
                except ValueError as error:
                    # Do not echo selectors, values, operation keys or arguments.
                    from .workbench_commands import WorkCommandError
                    location = pointer if len(pointer) <= 200 else '[deep selection]'
                    failure = WorkCommandError(f'Source copy at {location}: {error}')
                    if hasattr(error, 'recovery_argv'):
                        failure.recovery_argv = error.recovery_argv
                    raise failure from None
            return {key: walk(child, pointer + '/' + str(key).replace('~', '~0').replace('/', '~1'))
                    for key, child in node.items()}
        if isinstance(node, list):
            return [walk(child, pointer + '/' + str(index)) for index, child in enumerate(node)]
        return node
    return walk(value)


def has_sources(value) -> bool:
    if isinstance(value, dict):
        return "$source" in value or any(has_sources(v) for v in value.values())
    return isinstance(value, list) and any(has_sources(v) for v in value)


def describe(snapshot: dict, text_id=None, first=1, count=40, tokens=True) -> dict:
    if not 1 <= count <= 100 or first < 1:
        raise ValueError("Use a positive first line and 1 to 100 lines")
    if text_id is None:
        return {key: {k: item[k] for k in ("source_path", "source_sha256", "channel", "page")}
                | {"line_count": len(item["lines"])} for key, item in snapshot["texts"].items()}
    if text_id not in snapshot["texts"]:
        raise SourceTextIdError(snapshot, text_id)
    lines = snapshot["texts"][text_id]["lines"]
    return {"text": text_id, "lines": [
        {"line": number, "text": line, **({"tokens": [
            {"value": match[0], "reference": {"$source": f"{text_id}:L{number}:T{index}"}}
            for index, match in enumerate(TOKEN.finditer(line), 1)]} if tokens else {})}
        for number, line in enumerate(lines, 1) if first <= number < first + count],
        "line_count":len(lines),"has_more":len(lines)>=first+count,"next_first":min(first+count,len(lines)+1)}


def literal_occurrences(snapshot, text_id, literal, first=1, count=20):
    """Issue exact multi-token handles; every actual occurrence stays selectable."""
    if not isinstance(literal,str) or not literal or len(literal)>256 or literal!=literal.strip():
        raise ValueError('Select a bounded exact nonblank literal without surrounding whitespace')
    projection=describe(snapshot,text_id,first,count,tokens=False)
    occurrences=[];more=False
    for row in projection['lines']:
        start=0
        while True:
            at=row['text'].find(literal,start)
            if at<0:break
            if len(occurrences)==100:more=True;break
            occurrences.append({'line':row['line'],'value':literal,
                'reference':{'$source':f'{text_id}:L{row["line"]}:C{at}-{at+len(literal)}'}})
            start=at+1
    item=snapshot['texts'][text_id]
    return {'text':text_id,'source':{k:item[k] for k in ('source_path','source_sha256','channel','page')},
        'occurrences':occurrences,'occurrences_has_more':more,'lines_has_more':projection['has_more'],
        'next_first':projection['next_first'], 'semantics':'Exact bytes only; select an occurrence explicitly. No trim, classification or unique-occurrence assumption.'}
