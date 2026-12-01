"""Açık Roboflow veri setlerini YOLOv8 formatında data/public/ altına indirir.

API anahtarı .env dosyasındaki ROBOFLOW_API_KEY'den okunur (Git dışında).
Kullanım (.venv-ml ile, repo kökünden):  python tools/fetch_public.py
"""

import json
import os
import pathlib
import sys

from roboflow import Roboflow

DATASETS = {
    'tableros': ('usach-hvvt7', 'tableros-dataset-v3'),
    'electrical_devices': ('insulators-break-fault', 'electrical-devices-gvpsa'),
    'lions': ('evanintern', 'lions-ejru0'),
    'switchgear_leftover': ('navyas-workspace-b6pwh', 'switgear-leftoverpart-detection'),
    'control_panels': ('control-panel-azure', 'control-panels'),
    'merge_components': ('przemyslaw-niedziela', 'mergeelectricalcomponents'),
}


def api_key():
    for line in pathlib.Path('.env').read_text(encoding='utf-8').splitlines():
        if line.startswith('ROBOFLOW_API_KEY='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('.env içinde ROBOFLOW_API_KEY yok')


def main():
    out_root = pathlib.Path('data/public')
    out_root.mkdir(parents=True, exist_ok=True)
    rf = Roboflow(api_key=api_key())
    report = {}
    only = set(sys.argv[1:])
    for name, (ws, proj) in DATASETS.items():
        if only and name not in only:
            continue
        try:
            project = rf.workspace(ws).project(proj)
            versions = project.versions()
            if not versions:
                report[name] = {'status': 'no_version'}
                print(f'{name}: yayınlanmış sürüm yok', flush=True)
                continue
            version = max(versions, key=lambda v: int(str(v.version).split('/')[-1]))
            target = out_root / name
            version.download('yolov8', location=str(target), overwrite=True)
            n = sum(1 for _ in target.rglob('*.jpg')) + sum(1 for _ in target.rglob('*.png'))
            report[name] = {'status': 'ok', 'version': str(version.version), 'images': n,
                            'license': getattr(project, 'license', None)}
            print(f'{name}: {n} görüntü', flush=True)
        except Exception as exc:  # her seti bağımsız dene
            report[name] = {'status': 'error', 'error': str(exc)[:300]}
            print(f'{name}: HATA {str(exc)[:200]}', flush=True)
    (out_root / 'fetch_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
