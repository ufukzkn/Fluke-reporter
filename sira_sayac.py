"""Sıra kutusundaki cihaz sayısını tahmin eden küçük ağ (1,6 MB, işlemcide sıra başına birkaç ms).
Eğitimde görmediği 49 sırada sayı 10 sıranın 8'inde en çok 1 şaşıyor; uzun sıraları biraz eksik sayar. Ekranda hep "yaklaşık" yazılır."""
import pathlib

import numpy as np

import tespit

AGIRLIK = pathlib.Path(__file__).resolve().parent / 'models/sira_sayac.pt'
TURLER = ['mcb', 'mpcb', 'contactor', 'relay', 'fuse', 'capacitor']   # eğitimdeki sıra: değişmez
YUK, EN_COK = 48, 768   # ağın girdi yüksekliği ve en çok genişliği (px)
_AG = []


def torch_ag():
    """Ağın eğitildiği torch hâli; yalnız .onnx üretmek (tools/onnx_cevir.py) ve .onnx yoksa çalıştırmak için."""
    import torch
    from torch import nn
    import torch.nn.functional as F

    class Ag(nn.Module):   # katman adları ağırlık dosyasındaki adlarla aynı kalmalı
        def __init__(self):
            super().__init__(); L = []; g = 3
            for i, k in enumerate((16, 40, 96)):
                L += [nn.Conv2d(g, k, 3, (2, 2) if i < 2 else (2, 1), 1, bias=False), nn.BatchNorm2d(k), nn.ReLU(),
                      nn.Conv2d(k, k, 3, 1, 1, bias=False), nn.BatchNorm2d(k), nn.ReLU()]; g = k
            self.a = nn.Sequential(*L)
            self.b = nn.ModuleList([nn.Conv1d(192, 96, 1)] + [nn.Conv1d(96, 96, 5, padding=2 * d, dilation=d) for d in (1, 2, 4, 8, 1)])
            self.t = nn.Embedding(len(TURLER), 96); self.c = nn.Conv1d(96, 1, 1)

        def forward(self, x, t):
            x = self.a(x); x = torch.cat([x.mean(2), x.amax(2)], 1); x = F.relu(self.b[0](x)) + self.t(t)[..., None]
            for m in list(self.b)[1:]:
                x = x + F.relu(m(x))
            return F.softplus(self.c(x)[:, 0] - 3)
    ag = Ag(); ag.load_state_dict(torch.load(AGIRLIK, map_location='cpu', weights_only=True))
    return ag.eval()


def _calistir(x, t):
    """x: (1, 3, YUK, genişlik), t: tür sırası. Döner: sütun başına cihaz payı."""
    if not _AG:
        f = tespit.onnx_yolu(AGIRLIK)
        try:
            o = tespit.oturum(f) if f.exists() else None
        except ImportError:   # program güncellendi ama yeni paket daha kurulmadı: eski yol
            o = None
        _AG.append(o or torch_ag())
    a = _AG[0]
    if hasattr(a, 'get_inputs'):
        return a.run(None, {'x': x, 't': np.array([t], np.int64)})[0][0]
    import torch
    with torch.no_grad():
        return a(torch.from_numpy(x), torch.tensor([t]))[0].numpy()


def say(foto, sinif, kutu):
    """foto: PIL görüntüsü, sinif: 'relay_row' gibi. Tahmini cihaz sayısı; türü bilinmeyen (karışık) sırada None."""
    tur = sinif.removesuffix('_row')
    if tur not in TURLER or not AGIRLIK.exists():
        return None
    from PIL import Image
    x0, y0, x1, y1 = kutu; p = .08 * min(x1 - x0, y1 - y0)
    q = foto.crop((int(x0 - p), int(y0 - p), int(x1 + p), int(y1 + p)))
    if y1 - y0 > 2.3 * (x1 - x0):   # dikey sıra yatırılır; eninden biraz uzun kutuda da cihazlar çoğunlukla yan yanadır
        q = q.rotate(90, expand=True)
    q = q.resize((max(8, int(q.width * (64 / q.height))), 64), Image.Resampling.BICUBIC)
    a = np.asarray(q); w = min(EN_COK, max(32, int(round(a.shape[1] * YUK / 64))))
    x = tespit.kucult(a / np.float32(255), YUK, w)
    x = (x - x.mean()) / (x.std(ddof=1) + .05); n = (w + 3) // 4
    x = np.pad(x, ((0, 0), (0, n * 4 - w), (0, 0))).transpose(2, 0, 1)[None].astype(np.float32)
    return max(2, round(float(_calistir(np.ascontiguousarray(x), TURLER.index(tur))[:n].sum())))
