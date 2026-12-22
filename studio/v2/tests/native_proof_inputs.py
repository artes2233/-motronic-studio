#!/usr/bin/env python3
"""Static checks only. Never runs a guest, application, build or browser."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import zipfile

SOURCE = 'a8bf99f3a658a8db4351cb829680fd56763cdfbe'
TREE = 'd1efa1657e67610e19972ef3e3e5acd8828da316'
WORKER_SOURCE = '79140ad4522fe5c5e99916586c41f265a00b00b8'
PACKAGE_SHA = '1db4908ab618fd02f691ffbe686680af4b775f99e399fc330ebfaaa590e58184'
PINS = {
    '7951.bin': (32768, '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),
    'mask.bin': (8192, '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'),
    'normal_dme31.json': (11868, 'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'),
    'stand_zero.boot.csv': (142, '416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'),
    'MotronicMapWorker12B25.exe': (2983045, '3ad15da016eb91c9f3b4abd1b0cb807fc798bf1e5ab6083545bd8338a1791dfc'),
}
BUILDER_INPUTS = (
    'studio/windows/v1.3.6/monitor', 'studio/v2/tests/build_fuel_pair.cjs',
    'studio/v2/host/IsolatedWorker.cs', 'studio/v2/host/IacReceiptReader.cs',
    'studio/v2/host/LogicalIoReceiptReader.cs',
)

def check(ok, code):
    if not ok:
        raise ValueError(code)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verify_package(file, package_sha=PACKAGE_SHA, pins=PINS):
    # Cheap size gate precedes reading; hash and ZIP are read from the same file descriptor.
    with open(file, 'rb') as stream:
        info = os.fstat(stream.fileno())
        check(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 8_000_000, 'ARCHIVE_SIZE_OR_TYPE')
        check(digest(stream.read()) == package_sha, 'ARCHIVE_SHA_MISMATCH')
        stream.seek(0)
        assets = {}
        with zipfile.ZipFile(stream) as z:
            for member in z.infolist():
                p = PurePosixPath(member.filename)
                if p.name not in pins or p.parent.name != 'runtime-win':
                    continue
                check(not p.is_absolute() and '..' not in p.parts and '\\' not in member.filename and ':' not in member.filename, 'UNSAFE_MEMBER')
                check(p.name not in assets, 'DUPLICATE_MEMBER')
                size, sha = pins[p.name]
                check(member.file_size == size, 'MEMBER_SIZE_MISMATCH:'+p.name)
                with z.open(member) as part:
                    data = part.read(size+1)
                check(len(data) == size and digest(data) == sha, 'MEMBER_SHA_MISMATCH:'+p.name)
                assets[p.name] = data
        check(assets.keys() == pins.keys(), 'INCOMPLETE_RUNTIME_CLOSURE')
    return assets

def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL).decode().strip()

def verify_source(root, allow_tree_only=False):
    head, tree = git(root, 'rev-parse', 'HEAD'), git(root, 'rev-parse', 'HEAD^{tree}')
    check(tree == TREE and (head == SOURCE or allow_tree_only), 'WRONG_STUDIO_SOURCE')
    check(not git(root, 'status', '--porcelain', '--untracked-files=no'), 'DIRTY_TRACKED_SOURCE')
    for part in BUILDER_INPUTS:
        check(git(root, 'rev-parse', 'HEAD:'+part) == git(root, 'rev-parse', WORKER_SOURCE+':'+part), 'WORKER_CONTRACT_CHANGED')
    return head == SOURCE

def stage(destination, assets):
    # Only a new empty runtime-win directory; never overwrites an installation.
    check(destination.name == 'runtime-win', 'DESTINATION_MUST_BE_NEW_RUNTIME_WIN')
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    try:
        for name, data in assets.items():
            with open(destination/name, 'xb') as stream:
                stream.write(data)
    except Exception:
        # Remove only files created within this invocation's new runtime directory.
        for name in assets:
            (destination/name).unlink(missing_ok=True)
        destination.rmdir()
        raise

def main():
    p = argparse.ArgumentParser()
    p.add_argument('checkout', type=Path)
    p.add_argument('private_zip', type=Path)
    p.add_argument('--browser', type=Path, help='Existing Windows browser; discovery only, does not prove launch.')
    p.add_argument('--private-stage', type=Path, help='Opt-in staging into this checkout’s new studio/v2/runtime-win; never executes.');
    p.add_argument('--review-tree-only', action='store_true', help='Static audit of identical Git tree; cannot stage files.')
    ns = p.parse_args()
    try:
        exact = verify_source(ns.checkout, ns.review_tree_only)
        assets = verify_package(ns.private_zip)
        if ns.private_stage:
            check(exact and not ns.review_tree_only, 'STAGE_NEEDS_EXACT_CHECKOUT')
            check(sys.platform == 'win32', 'STAGE_ONLY_ON_APPROVED_WINDOWS')
            check(ns.private_stage.absolute() == ns.checkout.absolute()/'studio'/'v2'/'runtime-win', 'WRONG_STAGE_DESTINATION')
            stage(ns.private_stage, assets)
        browser = 'NOT_DISCOVERED'
        if ns.browser:
            browser = 'BROWSER_FILE_PRESENT_UNVERIFIED' if ns.browser.is_file() and ns.browser.suffix.lower()=='.exe' else 'BROWSER_NOT_FOUND'
        print(json.dumps({'schema':'motronic.native-proof-readiness/v1','source':SOURCE,
            'sourceMatch':'EXACT_COMMIT' if exact else 'EXACT_TREE_STATIC_REVIEW_ONLY',
            'workerContract':'UNCHANGED_FROM_INDEPENDENT_ALPHA5_BUILD',
            'privateAssetsMatched':sorted(assets), 'privateRuntimeStaged':bool(ns.private_stage),
            'windows':sys.platform == 'win32','browser':browser,
            'status':'INPUTS_MATCHED_NOT_LAUNCHED','nativeRun':'NOT_RUN',
            'next': 'LOCAL_BUILD_AND_APPROVED_SESSION' if sys.platform=='win32' else 'APPROVED_ISOLATED_WINDOWS_REQUIRED'},indent=2))
    except (ValueError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as e:
        # No host paths, private ZIP names or bytes in exported receipts or failures.
        print(json.dumps({'status':'BLOCKED','nativeRun':'NOT_RUN','reason':str(e) if isinstance(e,ValueError) else type(e).__name__}))
        return 2
    return 0

if __name__ == '__main__':
    sys.exit(main())
