"""Package the assignment's ZIP alternative without databases, secrets or caches."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = (
    'README.md', 'ASSUMPTIONS.md', 'DECISIONS.md', 'TASKS.md',
    'submission.json', '.env.example', '.gitignore', 'schema.sql', 'pytest.ini',
    'run_agent.py', 'run_sql.py', 'requirements.txt', 'requirements-dev.txt',
    'requirements-report.txt', 'requirements.lock',
)
DIRECTORIES = ('src', 'context', 'tests', 'evaluation', 'tools', 'docs')


def build() -> Path:
    evaluation = ROOT / 'evaluation/qwen_results.json'
    evidence = json.loads(evaluation.read_text(encoding='utf-8'))
    public_ids = {case['id'] for case in evidence['cases'] if case['category'] == 'public'}
    if len(evidence['cases']) != 20 or public_ids != {f'Q{i}' for i in range(1,11)}:
        raise ValueError('Finish the live evaluation before packaging the submission.')
    if not evidence['model_configured'] or any(case['outcome']!='pass' for case in evidence['cases'] if case['category']=='public'):
        raise ValueError('Resolve public question failures before packaging.')
    modified_path = ROOT / 'evaluation/qwen_modified_results.json'
    modified = json.loads(modified_path.read_text(encoding='utf-8'))
    if len(modified['cases'])!=10 or modified['summary']['passed']!=10:
        raise ValueError('Finish the changed-data/date validation before packaging.')
    for run in (evidence,modified):
        for name,digest in run['source_sha256'].items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
                raise ValueError(f'Evaluation is stale for {name}; rerun after code changes.')
    if (ROOT / 'docs/report.pdf').stat().st_mtime < max(evaluation.stat().st_mtime,modified_path.stat().st_mtime,(ROOT/'evaluation/test_results.xml').stat().st_mtime):
        raise ValueError('Rebuild the PDF from the latest evaluation before packaging.')
    files = [ROOT / name for name in ROOT_FILES]
    for directory in DIRECTORIES:
        files.extend(path for path in (ROOT / directory).rglob('*')
                     if path.is_file() and '__pycache__' not in path.parts
                     and path.suffix in {'.py', '.md', '.json', '.xml', '.sql', '.txt', '.yaml', '.pdf'}
                     and (path.suffix != '.pdf' or path.name == 'report.pdf'))
    # These serving inputs have extensionless/example names.
    files.extend(ROOT / 'context' / name for name in ('ollama.Modelfile', 'ollama.env.example'))
    files = sorted(set(files))
    missing = [str(path.relative_to(ROOT)) for path in files if not path.is_file()]
    if missing:
        raise ValueError(f'Missing submission files: {missing}')
    manifest = {}
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        if path.name == '.env' or path.suffix in {'.duckdb', '.key', '.log', '.pyc'}:
            raise ValueError(f'Restricted file in package: {relative}')
        manifest[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    output = ROOT / 'artifacts/FHTHA-submission.zip'
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())
        archive.writestr('MANIFEST.sha256.json', json.dumps(manifest, indent=2) + '\n')
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError('ZIP integrity check failed.')
        for name, digest in manifest.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError(f'Package checksum mismatch: {name}')
    print(json.dumps({'zip': str(output.relative_to(ROOT)), 'source_files': len(files),
                      'bytes': output.stat().st_size, 'sha256': hashlib.sha256(output.read_bytes()).hexdigest()}))
    return output


if __name__ == '__main__':
    build()
