# Shipped data goes where paths.py looks when there is no repo checkout (overte_mcp/_data),
# mirroring the wheel's only-include/sources mapping in pyproject.toml. Built file by file so
# gitignored e2e leftovers (data/scripts/_e2e-*) never reach the frozen exe.
import glob as _glob, os as _os
_ship=[('scripts/overte-mcp-bridge.js','overte_mcp/_data/bridge')]
for _d in('props','scripts','locations'):
    for _f in sorted(_glob.glob(_os.path.join('data',_d,'*'))):
        if _os.path.isfile(_f)and not _os.path.basename(_f).startswith('_e2e-'):_ship.append((_f,'overte_mcp/_data/'+_d))
a=Analysis(['run_server.py'],pathex=['src'],datas=[('src/overte_mcp','overte_mcp')]+_ship,
    hiddenimports=['uvicorn.logging','uvicorn.loops','uvicorn.loops.asyncio','uvicorn.protocols','uvicorn.protocols.http','uvicorn.protocols.http.httptools_impl','uvicorn.protocols.http.h11_impl','uvicorn.lifespan','uvicorn.lifespan.on'],
    excludes=['tkinter','setuptools','pip','wheel','test','tests','unittest','_distutils_hack'],noarchive=True)
_keep=['fastmcp-','mcp-','prefab_ui-','opentelemetry-','email_validator-']
_saved=[e for e in a.datas if isinstance(e,tuple)and any(k in str(e[0]) for k in _keep)and'.dist-info'in str(e[0])]
for _l in[a.datas,a.binaries,a.zipfiles,a.scripts]:_l[:]=[e for e in _l if not(isinstance(e,tuple)and'.dist-info'in str(e[0]))]
a.datas.extend(_saved)
for s in['torch','playwright','bitsandbytes','llvmlite','pyarrow','pymupdf','grpc','numba','Cython','google','azure','boto3','botocore','matplotlib','PIL','pandas','scipy','sklearn','onnxruntime']:
    a.binaries=[b for b in a.binaries if s not in b[0].lower()]
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,a.binaries,a.zipfiles,a.datas,name='overte-mcp-backend',debug=False,strip=False,upx=False,upx_exclude=[],runtime_tmpdir=None,console=False)
