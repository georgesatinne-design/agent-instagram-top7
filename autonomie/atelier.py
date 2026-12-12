"""Entrée pour un ordonnanceur local. Les identifiants restent hors du moteur."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from .coffre import sync

ROOT = Path(__file__).resolve().parents[1]


def main():
    if os.getenv('GITHUB_ACTIONS'):
        raise SystemExit('Exécution locale uniquement')
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)/'atelier'
        root.mkdir(mode=0o700)
        with subprocess.Popen(['git','archive','HEAD'],cwd=ROOT,stdout=subprocess.PIPE) as archive:
            subprocess.run(['tar','-x','-C',str(root)],stdin=archive.stdout,check=True)
            if archive.wait():
                raise RuntimeError('Extraction incomplète')
        sync(root,'restaurer')
        env = {k:os.environ[k] for k in ('PATH','LANG','TZ','SSL_CERT_FILE','ILLYADERA_VOICE_MODEL')
               if k in os.environ}
        env.update(HOME=work,ILLYADERA_MULTI_COVER_ON='1',ILLYADERA_ISBN_DYNAMIC='1')
        try:
            subprocess.run([sys.executable,'-m','preparation_privee','CYCLE'],cwd=root,
                           env=env,timeout=2100,check=True)
        finally:
            sync(root,'sauvegarder')


if __name__=='__main__':
    main()
