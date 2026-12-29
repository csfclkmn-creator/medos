import io, os, sys, urllib.request, pyzipper
URL = "https://drive.usercontent.google.com/download?id=1kh2_-KnEy_ta3z6yVHX5iMiZnWj4ETF_&export=download&confirm=t"
SIZE = 48500145987
CHUNK = 16 * 1024 * 1024
class RangeFile(io.RawIOBase):
    def __init__(self): self.pos = 0; self.cache = {}
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=io.SEEK_SET):
        self.pos = off if whence == io.SEEK_SET else self.pos + off if whence == io.SEEK_CUR else SIZE + off
        return self.pos
    def _chunk(self, idx):
        if idx not in self.cache:
            start = idx * CHUNK; end = min(SIZE, start + CHUNK) - 1
            req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0', 'Range': f'bytes={start}-{end}'})
            self.cache[idx] = urllib.request.urlopen(req, timeout=180).read()
            if len(self.cache) > 6: self.cache.pop(next(iter(self.cache)))
        return self.cache[idx]
    def read(self, n=-1):
        if n is None or n < 0: n = SIZE - self.pos
        n = min(n, SIZE - self.pos); out = bytearray()
        while n > 0:
            data = self._chunk(self.pos // CHUNK); within = self.pos % CHUNK
            take = min(n, len(data) - within)
            out += data[within:within+take]; self.pos += take; n -= take
        return bytes(out)
prefix = sys.argv[1]
zf = pyzipper.AESZipFile(RangeFile())
names = [n for n in zf.namelist() if n.startswith(prefix) and not n.endswith('/')]
names.sort(key=lambda n: zf.getinfo(n).header_offset)
pwd = os.environ['MEDOS_PWD'].encode()
for i, name in enumerate(names):
    raw = zf.read(name, pwd=pwd)
    os.makedirs(os.path.dirname(name) or '.', exist_ok=True)
    open(name, 'wb').write(raw)
    if i % 5000 == 0: print(i, '/', len(names), flush=True)
print('extracted', len(names))
