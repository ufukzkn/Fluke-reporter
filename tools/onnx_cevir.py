"""Programla gelen modelleri .onnx'e çevirir (yalnız geliştirme bilgisayarı; model değişince bir kez).
Gerekenler: torch, ultralytics, onnx. Kullanım: .venv-ml/Scripts/python.exe -X utf8 tools/onnx_cevir.py [onnx paketinin klasörü]"""
import os
import pathlib
import shutil
import sys
import tempfile

KOK = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(KOK)); sys.path += sys.argv[1:2]
os.environ.update(YOLO_AUTOINSTALL='False', CUDA_VISIBLE_DEVICES='')
import rapor_index as ri  # noqa: E402
import sira_sayac  # noqa: E402
import tespit  # noqa: E402


def main():
    import torch
    from ultralytics import YOLO
    with tempfile.TemporaryDirectory() as t:
        for ad in (ri.ANA_MODEL, ri.SIRA_MODELI, ri.EKRAN_MODELI):
            pt = KOK / ri.model_yolu(ad); k = pathlib.Path(t) / 'm.pt'; shutil.copyfile(pt, k)   # asıl ağırlık klasörüne geçici dosya düşmesin
            y = YOLO(str(k)).export(format='onnx', imgsz=640, dynamic=True, simplify=False, opset=17, verbose=False)
            shutil.copyfile(y, tespit.onnx_yolu(pt)); print(ad, round(tespit.onnx_yolu(pt).stat().st_size / 1e6, 1), 'MB')
        ag = sira_sayac.torch_ag(); f = tespit.onnx_yolu(sira_sayac.AGIRLIK)
        torch.onnx.export(ag, (torch.zeros(1, 3, sira_sayac.YUK, 256), torch.zeros(1, dtype=torch.long)), str(f), opset_version=17, dynamo=False,
                          input_names=['x', 't'], output_names=['n'], dynamic_axes={'x': {3: 'w'}, 'n': {1: 'g'}}); print('sira_sayac', round(f.stat().st_size / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
