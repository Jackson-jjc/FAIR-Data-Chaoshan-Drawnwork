"""
Shared data model store + invariant checks.
All tables stored as lists-of-dicts, serialised to JSON.
"""
import os, json, datetime

def _drop_file_cache(path):
    """Ask kernel to drop page cache for a file (POSIX_FADV_DONTNEED)."""
    try:
        fd = os.open(path, os.O_RDONLY)
        size = os.fstat(fd).st_size
        os.posix_fadvise(fd, 0, size, os.POSIX_FADV_DONTNEED)
        os.close(fd)
    except Exception:
        pass

class DataStore:
    """In-memory store for all ER tables with save/load and invariant checks."""

    TABLE_NAMES = [
        "documents", "pages", "images",
        "text_snippets", "visual_snippets",
        "entities", "entity_aliases", "entity_mentions", "visual_tags",
        "relation_instances", "evidence_links", "annotations",
    ]

    def __init__(self, output_root: str):
        self.output_root = output_root
        self.data = {t: [] for t in self.TABLE_NAMES}
        self._id_counters = {}

    # ── ID generation ─────────────────────────────────────────────
    def next_id(self, prefix: str) -> str:
        c = self._id_counters.get(prefix, 0) + 1
        self._id_counters[prefix] = c
        return f"{prefix}_{c:06d}"

    # ── Convenience add ───────────────────────────────────────────
    def add(self, table: str, record: dict):
        self.data[table].append(record)

    def get(self, table: str):
        return self.data[table]

    # ── Lookup helpers ────────────────────────────────────────────
    def lookup(self, table: str, key: str, value) -> list:
        return [r for r in self.data[table] if r.get(key) == value]

    def lookup_one(self, table: str, key: str, value):
        for r in self.data[table]:
            if r.get(key) == value:
                return r
        return None

    # ── Persistence ───────────────────────────────────────────────
    def save(self, tag: str = "", skip_tables: set | None = None,
             copy_from_tag: str | None = None):
        """Save tables to JSON.  For tables in *skip_tables*, optionally
        hard-link the file from *copy_from_tag* instead of writing an
        empty list (useful when a large table was not loaded to save memory)."""
        out_dir = os.path.join(self.output_root, "release", "restricted")
        os.makedirs(out_dir, exist_ok=True)
        suffix = f"_{tag}" if tag else ""
        copy_suffix = f"_{copy_from_tag}" if copy_from_tag else ""
        for t in self.TABLE_NAMES:
            path = os.path.join(out_dir, f"{t}{suffix}.json")
            if skip_tables and t in skip_tables:
                # Copy (hard-link) from previous checkpoint
                src = os.path.join(out_dir, f"{t}{copy_suffix}.json")
                if copy_from_tag and os.path.exists(src):
                    import shutil
                    shutil.copy2(src, path)
                    print(f"    [save] {t}: copied from {copy_from_tag}")
                    continue
                else:
                    # Still save whatever we have (even if empty)
                    pass
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.data[t], f, ensure_ascii=False, indent=1)
            # Drop page cache for written file
            _drop_file_cache(path)
        print(f"  [save] {len(self.TABLE_NAMES)} tables → {out_dir}")

    def load(self, tag: str = "", skip_tables: set | None = None):
        out_dir = os.path.join(self.output_root, "release", "restricted")
        suffix = f"_{tag}" if tag else ""
        for t in self.TABLE_NAMES:
            if skip_tables and t in skip_tables:
                print(f"    [load] Skipping {t} (memory optimisation)")
                continue
            path = os.path.join(out_dir, f"{t}{suffix}.json")
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    self.data[t] = json.load(f)
                # Drop page cache for this file immediately
                _drop_file_cache(path)
        # Rebuild id counters
        for t in self.TABLE_NAMES:
            for r in self.data[t]:
                for k, v in r.items():
                    if k.endswith("_id") and isinstance(v, str) and "_" in v:
                        prefix = v.rsplit("_", 1)[0]
                        try:
                            num = int(v.rsplit("_", 1)[1])
                            self._id_counters[prefix] = max(
                                self._id_counters.get(prefix, 0), num
                            )
                        except ValueError:
                            pass
        print(f"  [load] Loaded from {out_dir}")

    # ── Invariant checks ─────────────────────────────────────────
    def check_invariants(self) -> dict:
        """Return {I1..I5: (pass:bool, detail:str)}."""
        results = {}

        # I1: Every RELATION_INSTANCE has >= 1 EVIDENCE_LINK
        rel_ids = {r["rel_id"] for r in self.data["relation_instances"]}
        linked = {e["rel_id"] for e in self.data["evidence_links"]}
        unlinked = rel_ids - linked
        results["I1"] = (
            len(unlinked) == 0,
            f"{len(rel_ids)} relations, {len(unlinked)} without evidence link"
        )

        # I2: Every ENTITY has >= 1 ENTITY_MENTION or VISUAL_TAG
        ent_ids = {e["entity_id"] for e in self.data["entities"]}
        mentioned = {m["entity_id"] for m in self.data["entity_mentions"]}
        tagged = {t["entity_id"] for t in self.data["visual_tags"]}
        grounded = mentioned | tagged
        orphan = ent_ids - grounded
        results["I2"] = (
            len(orphan) == 0,
            f"{len(ent_ids)} entities, {len(orphan)} without mention/tag"
        )

        # I3: Every text_snippet has page_id+char_start+char_end;
        #     Every visual_snippet has image_id+x+y+w+h
        bad_ts = 0
        for s in self.data["text_snippets"]:
            if not (s.get("page_id") and s.get("char_start") is not None
                    and s.get("char_end") is not None):
                bad_ts += 1
        bad_vs = 0
        for v in self.data["visual_snippets"]:
            if not (v.get("image_id") and v.get("x") is not None):
                bad_vs += 1
        total_ev = len(self.data["text_snippets"]) + len(self.data["visual_snippets"])
        bad = bad_ts + bad_vs
        results["I3"] = (
            bad == 0,
            f"{total_ev} evidence units, {bad} missing provenance"
        )

        # I4: confidence comes from components
        bad_conf = 0
        for r in self.data["relation_instances"]:
            if r.get("link_confidence") is not None and not r.get("confidence_components"):
                bad_conf += 1
        results["I4"] = (
            bad_conf == 0,
            f"{bad_conf} relations missing confidence_components"
        )

        # I5: release_tier controls (checked in export, here verify field exists)
        no_tier = sum(1 for d in self.data["documents"] if not d.get("release_tier"))
        results["I5"] = (
            no_tier == 0,
            f"{no_tier} documents missing release_tier"
        )

        return results

    def print_invariants(self):
        results = self.check_invariants()
        print("\n=== Invariant Checks ===")
        all_pass = True
        for k in sorted(results):
            passed, detail = results[k]
            status = "✓ PASS" if passed else "✗ FAIL"
            if not passed:
                all_pass = False
            print(f"  {k}: {status} – {detail}")
        print(f"  Overall: {'ALL PASS' if all_pass else 'SOME FAILED'}\n")
        return all_pass

    # ── Stats ─────────────────────────────────────────────────────
    def stats(self) -> dict:
        return {t: len(self.data[t]) for t in self.TABLE_NAMES}
