"""Teşhis dosyasını GitHub'da ayrı 'teshis' dalına gönderir.

Çalışma klasörüne, açık dala ve programın dosyalarına dokunmaz: geçici bir dizin (index) dosyasıyla yalnız bu
dosyayı içeren bir commit kurulur ve yalnız 'teshis' dalına itilir. git yoksa ya da gönderilemezse (internet, yetki)
dosya yerelde kalır; hata mesajı döner.
"""
from __future__ import annotations

import os
import pathlib
import platform
import shutil
import subprocess
import tempfile

import depo

KOK = pathlib.Path(__file__).resolve().parent
NW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def _git(*a, env=None):
    r = subprocess.run(['git', *a], capture_output=True, text=True, cwd=str(KOK), env=env, creationflags=NW,
                       encoding='utf-8', errors='replace', timeout=120)
    return r.returncode, (r.stdout or '').strip(), (r.stderr or '').strip()


def gonder(dosya, klasor='teshis'):
    """dosya → teshis dalında <klasor>/<dosya adı>. Döner: (başarılı mı, açıklama)."""
    dosya = pathlib.Path(dosya)
    if shutil.which('git') is None:
        return False, 'git bulunamadı'
    GITHUB = depo.calisan(_git) or depo.ADRESLER[0]   # deponun adı değişmiş olabilir
    ref = 'refs/fluke_teshis/teshis'
    if _git('fetch', '-q', GITHUB, f'+refs/heads/teshis:{ref}')[0] != 0 and \
            _git('ls-remote', '--exit-code', GITHUB, 'refs/heads/teshis')[0] == 2:
        _git('update-ref', '-d', ref)   # dal GitHub'da silinmiş (eski günlükler temizlendi): yerel kopyasından geri getirme
    var = _git('rev-parse', '-q', '--verify', ref)[0] == 0
    env = dict(os.environ)
    env['GIT_INDEX_FILE'] = os.path.join(tempfile.gettempdir(), f'fluke_teshis_{os.getpid()}.index')
    env.setdefault('GIT_AUTHOR_NAME', 'Fluke Teshis'); env.setdefault('GIT_AUTHOR_EMAIL', 'teshis@fluke-reporter.local')
    env.setdefault('GIT_COMMITTER_NAME', env['GIT_AUTHOR_NAME']); env.setdefault('GIT_COMMITTER_EMAIL', env['GIT_AUTHOR_EMAIL'])
    try:
        _git('read-tree', ref if var else '--empty', env=env)
        k, blob, h = _git('hash-object', '-w', str(dosya))
        if k:
            return False, h
        _git('update-index', '--add', '--cacheinfo', f'100644,{blob},{klasor}/{dosya.name}', env=env)
        k, agac, h = _git('write-tree', env=env)
        k, cm, h = _git('commit-tree', agac, *(['-p', ref] if var else []), '-m', f'Teşhis: {dosya.name}', env=env)
        if k:
            return False, h
        k, o, h = _git('push', '-q', GITHUB, f'{cm}:refs/heads/teshis')
        return (True, f'teshis dalı, {klasor}/{dosya.name}') if k == 0 else (False, (h or o)[-300:])
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    finally:
        try:
            os.unlink(env['GIT_INDEX_FILE'])
        except OSError:
            pass
