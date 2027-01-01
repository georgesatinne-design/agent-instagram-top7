"""Inventaire statique local, sans importer les agents ni publier de données."""
import ast
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def inventorier():
    base=Path(__file__).resolve().parents[1]
    paths=subprocess.check_output(['git','ls-files','--','*.py','.github/workflows/*.yml',
                                   'autonomie/atelier.yml.in'],cwd=base,text=True).splitlines()
    modules={}
    doublons=defaultdict(list)
    flux={}
    for path in paths:
        text=(base/path).read_text()
        if not path.endswith('.py'):
            flux[path]=dict(cron=re.findall(r"cron: ['\"]([^'\"]+)",text),
                            desactive='if: false' in text,ecriture='contents: write' in text,
                            commandes=sorted(set(re.findall(r'python3? (?:-m )?([\w.]+)',text))))
            continue
        tree=ast.parse(text)
        refs=set()
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):
                refs.update(alias.name for alias in node.names)
            elif isinstance(node,ast.ImportFrom):
                prefix='.'*node.level+(node.module or '')
                if node.module:refs.add(prefix)
                else:refs.update(prefix+alias.name for alias in node.names)
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.end_lineno-node.lineno>=4:
                key=hashlib.sha256(ast.dump(ast.Module(body=node.body,type_ignores=[])).encode()).hexdigest()
                doublons[key].append(f'{path}:{node.lineno} {node.name}')
        modules[path]=sorted(refs)
    names={m.split('/')[0].removesuffix('.py') for m in modules}
    external={r.split('.')[0] for m,rs in modules.items() if not m.startswith('tests/')
              for r in rs if not r.startswith('.')} - names - sys.stdlib_module_names
    return dict(flux=flux,imports=modules,externes=sorted(external),
                corps_identiques=[items for items in doublons.values() if len(items)>1])


if __name__=='__main__':
    print(json.dumps(inventorier(),ensure_ascii=False,indent=2))
