"""Private candidate, not wired into any production workflow."""
from hashlib import sha1
import re

README = b"Test Journey video release archive anchor. The MP4s are attached release assets.\n"
README_GIT = sha1(b"blob " + str(len(README)).encode() + b"\0" + README).hexdigest()
HEX = re.compile(r"[0-9a-f]{40}")

def guard_archive(api, pinned_commit):
    """Allow only an exact pinned SHA with an inspectable README-only archive tree."""
    if type(pinned_commit) is not str or not HEX.fullmatch(pinned_commit):
        raise ValueError("archive commit is not pinned")
    obj = api("git/commits/" + pinned_commit)
    if obj.get("sha") != pinned_commit:
        raise ValueError("archive commit mismatch")
    tree_sha = obj.get("tree", {}).get("sha")
    if type(tree_sha) is not str or not HEX.fullmatch(tree_sha):
        raise ValueError("invalid archive tree")
    tree = api("git/trees/" + tree_sha + "?recursive=1")
    if tree.get("sha") != tree_sha or tree.get("truncated") is not False:
        raise ValueError("archive tree was not completely verified")
    items = [(x.get("path"), x.get("mode"), x.get("type"), x.get("sha")) for x in tree.get("tree",[])]
    if items != [("README.md", "100644", "blob", README_GIT)]:
        raise ValueError("archive target contains unexpected paths or contents")
    return pinned_commit

def require_draft_target(release, pinned_commit):
    if release.get("target_commitish") != pinned_commit:
        raise ValueError("draft does not use the archive anchor")
