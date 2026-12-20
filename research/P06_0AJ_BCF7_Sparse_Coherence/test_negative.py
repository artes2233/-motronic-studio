import pathlib,tempfile,sys
from audit import pin, ZIP_SHA, PRIOR_SHA
for path,expect in zip(sys.argv[1:],(ZIP_SHA,PRIOR_SHA)):
    data=bytearray(pathlib.Path(path).read_bytes())
    with tempfile.TemporaryDirectory() as d:
        p=pathlib.Path(d)/'altered.zip'
        data[len(data)//2]^=1;p.write_bytes(data)
        try:pin(p,expect)
        except ValueError as e:assert str(e)=='archive SHA mismatch'
        else:raise AssertionError('wrong SHA accepted')
        print('PASS one-byte corrupted archive rejected:',pathlib.Path(path).name)
