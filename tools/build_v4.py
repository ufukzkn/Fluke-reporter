"""4. tur veri seti: data/yolo/ours_v4 = train-v1 + train-v2 + train-v3 + train-v4.

build_v3 ile aynı kurallar (21 sınıf, grup/belirsiz/unknown örtülür, pano bazlı ve sınıf dengeli val,
test = test-v1 + test-v2). Önceki turların veri setlerine dokunmaz.
Kullanım: python tools/build_v4.py
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build_v3 as b3  # noqa: E402

b3.v2.ROOT = b3.ROOT = pathlib.Path('data/yolo/ours_v4')
b3.SOURCES = [(f'labels/train-v{i}/claude_labels.json', f'prelabels/train-v{i}/images') for i in (1, 2, 3, 4)]

if __name__ == '__main__':
    b3.main()
