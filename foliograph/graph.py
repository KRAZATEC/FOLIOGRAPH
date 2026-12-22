"""Use verified statement bindings only for ancestry and declared impact."""

from collections import defaultdict

from . import evidence as e


def lineage(vault, version, limit=4096):
    records = {}
    broken = []
    parents = defaultdict(set)
    children = defaultdict(set)
    missing = defaultdict(list)
    for (v,) in vault.db.execute("select id from versions limit ?", (limit + 1,)):
        if len(records) + len(broken) >= limit:
            raise ValueError("Graph size limit")
        try:
            p, h = vault.get(v)
        except e.CLAIM_ERRORS:
            broken.append(v)
            continue
        if h:
            records[v] = (p, h)
    if version not in records:
        raise KeyError(version)
    for v, (p, _) in records.items():
        for ref in p["inputs"]:
            u = ref["version_id"]
            if u not in records:
                missing[v].append(ref)
                continue
            source, h = records[u]
            if (
                h != ref["manifest_digest"]
                or p["project"] != source["project"]
                or source["outputs"][0]["blob_digest"] != ref["blob_digest"]
            ):
                missing[v].append(ref)
                continue
            parents[v].add(u)
            children[u].add(v)

    def walk(edges):
        visited = {version}
        todo = [version]
        while todo:
            for k in edges[todo.pop()]:
                if k not in visited:
                    visited.add(k)
                    todo.append(k)
        return sorted(visited - {version})

    ancestors = walk(parents)
    descendants = walk(children)
    return {
        "version": version,
        "ancestors": ancestors,
        "declared_descendants": descendants,
        "missing_bindings": {
            k: missing[k] for k in [version, *ancestors] if missing[k]
        },
        "unreadable_index_entries": broken,
        "scope": "Declared dependencies only. Descendant bytes were not checked.",
    }


def rebuild(vault, apply=False):
    claims = {}
    for path in (vault.root / "claims").glob("*/*"):
        h = "sha256:" + path.parent.name + path.name
        if vault.path("claims", h) != path:
            raise ValueError("Unexpected claim path")
        p = e.check(vault.read("claims", h), h)
        for o in p["outputs"]:
            v = o["version_id"]
            if v in claims:
                raise ValueError("Conflicting signed versions")
            claims[v] = h
    with vault.db:
        vault.db.execute("begin immediate")
        existing = dict(vault.db.execute("select id,manifest from versions"))
        if any(v not in claims for v, h in existing.items() if h):
            raise ValueError("Missing claims. Restore evidence first.")
        fixes = {v: h for v, h in claims.items() if existing.get(v) != h}
        if any(v in existing and not existing[v] for v in fixes):
            raise ValueError("Draft conflict")
        if apply:
            vault.db.executemany(
                "insert into versions values(?,null,?) on conflict(id) do update set manifest=excluded.manifest",
                fixes.items(),
            )
    return {"signed_versions": len(claims), "changes": fixes, "applied": apply}
