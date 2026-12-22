"""Review an unsigned add-on receipt. Paths must come directly from the operator."""

from . import evidence as e


def review(scene, receipt, glb):
    if receipt.is_symlink() or receipt.stat().st_size > 2**20:
        raise ValueError("Invalid receipt")
    record = e.parse(receipt.read_bytes())
    if record["profile"] != "selected-original-mesh-v1" or not record["objects"]:
        raise ValueError("Unexpected checkpoint")
    for path, kind, suffix in [(scene, "source", ".blend"), (glb, "output", ".glb")]:
        if (
            not path.is_file()
            or path.is_symlink()
            or path.name != record[kind]
            or path.suffix.lower() != suffix
        ):
            raise ValueError("Wrong checkpoint file")
        with path.open("rb") as f:
            if e.filehash(f)[0] != record[kind + "_digest"]:
                raise ValueError("File differs from checkpoint")
    return record


def ingest(vault, scene, receipt, glb, key, record, project, parents=()):
    if review(scene, receipt, glb) != record:
        raise ValueError("Checkpoint changed")
    tool = "Blender " + record["tool"]
    event = e.digest(e.canonical(record.get("event_id") or record)).split(":")[-1]

    def finalize(version):
        payload, root = vault.get(version)
        if not root:
            return vault.sign(version, key, reviewed=payload)
        if (
            payload["actor_key_id"]
            != e.fingerprint(key.public_key().public_bytes_raw())
            or vault.report(version)["lineage"] != "COMPLETE_FOR_DECLARED_SCOPE"
        ):
            raise ValueError("Previously signed checkpoint failed validation")
        return root

    source = vault.capture(
        scene,
        parents,
        request_key="blender-source-" + event,
        project=project,
        tool=tool,
        expected=record["source_digest"],
        checkpoint=record,
    )
    finalize(source)
    output = vault.capture(
        glb,
        [source],
        request_key="blender-output-" + event,
        project=project,
        tool=tool,
        expected=record["output_digest"],
        params={"scope": "selected objects"},
        export=True,
    )
    return output, finalize(output)
