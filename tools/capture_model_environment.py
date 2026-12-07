"""Record nonsecret local serving settings for reproducibility, never credentials."""
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_environment, model_config


def capture() -> None:
    load_environment()
    config = model_config()
    # This evidence helper is deliberately limited to the documented local server.
    if config['base_url'].rstrip('/') != 'http://127.0.0.1:11434/v1':
        raise ValueError('Only the local Ollama evidence endpoint is supported.')
    def request(path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request('http://127.0.0.1:11434/' + path, data=body,
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.load(response)
    details = request('api/show', {'model': config['model']})
    evidence = {
        'model': config['model'], 'endpoint': config['base_url'],
        'output_mode': config['mode'], 'timeout_seconds': config['timeout_seconds'],
        'plan_mode':config['plan_mode'],
        'reasoning_effort': config['reasoning_effort'],
        'ollama_version': request('api/version')['version'],
        'details': details.get('details'), 'parameters': details.get('parameters'),
        'python_version': sys.version.split()[0],
    }
    target = ROOT / 'evaluation/model_environment.json'
    target.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(evidence))


if __name__ == '__main__':
    capture()
