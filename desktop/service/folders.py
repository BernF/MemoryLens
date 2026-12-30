"""Personal folder selection is available only through the parent process pipe."""
import os
from dataclasses import replace
from outputs import Outputs
from pathlib import Path
from threading import Thread
from uuid import uuid4

from minidv_archiver import libraries, media_library as media, runtime, server


class Folders:
    def __init__(self, engine):
        self.engine = engine
        self.store = engine.store
        self.config = runtime.personal_config(list(libraries.active_rules(self.store)))
        self.outputs = Outputs(self.store, self.config.storage)
        self.activate(self.config)
        self.selection = None
        self.job = {"stage": "idle"}

    def resume_import(self):
        path = self.store.get_meta("personal_import")
        if path and path in self.config.media_dirs:
            self.rule = libraries.active_rules(self.store)[path]
            self.job = {"stage": "importing"}
            Thread(target=self.run, args=(Path(path), True), daemon=True).start()

    def activate(self, config):
        self.outputs.config = config
        server.CONFIG = self.engine.config = self.config = replace(config, outputs=self.outputs)

    def selected(self, key):
        if not self.selection or key != self.selection[0]:
            raise ValueError("Select a folder again.")
        return self.selection[1]

    def request(self, data):
        action = data["action"]
        if action == "status":
            return {"folders": list(self.config.media_dirs), "job": self.job,
                    "outputs": self.outputs.status()}
        if self.job["stage"] in ("previewing", "importing"):
            raise ValueError("Wait for the current operation to finish.")
        if action in ("films", "copies"):
            self.outputs.choose(action, data["path"], self.config.media_dirs)
            return self.request({"action": "status"})
        if action in ("convert", "skip"):
            self.outputs.decide(data.get("key"), action == "skip")
            return self.request({"action": "status"})
        if action == "select":
            path = Path(data["path"])
            if path.is_symlink() or media._reparse(path.lstat()) or not path.is_dir():
                raise ValueError("Choose a connected folder without symbolic links.")
            root = path.resolve(strict=True)
            if root != path:
                raise ValueError("Choose the original location directly.")
            self.outputs.check_source(root)
            saved = libraries.active_rules(self.store)
            if str(root) not in saved:
                runtime.personal_config([*saved, root])
            rule = saved.get(str(root), libraries.defaults(root))
            with os.scandir(root) as entries:
                next(entries, None)
            key = uuid4().hex
            self.selection = key, root
            self.job = {"stage": "idle"}
            return {"key": key, "folder": str(root), "exclude": rule["exclude"]}
        root = self.selected(data.get("key"))
        if action == "preview":
            rule = libraries.defaults(root)
            rule["exclude"] = data["exclude"]
            libraries.validate(rule)
            if any("\\" in rel or ":" in rel for rel in rule["exclude"]):
                raise ValueError("Separate folder names with /.")
            self.rule = rule
            self.job = {"stage": "previewing"}
            Thread(target=self.run, args=(root, False), daemon=True).start()
        elif action == "import" and self.job["stage"] == "preview":
            if data["exclude"] != self.rule["exclude"]:
                raise ValueError("Preview the updated exclusions first.")
            self.job = {"stage": "importing"}
            Thread(target=self.run, args=(root, True), daemon=True).start()
        else:
            raise ValueError("Preview this selection first.")
        return self.job

    def run(self, root, commit):
        try:
            paths = list(dict.fromkeys([*self.config.media_dirs, str(root)]))
            config = runtime.personal_config(paths)
            if not commit:
                scope = libraries.Scope(root, self.rule, config)
                result = libraries.preview(scope, self.store, lambda count: None)
                if result["errors"]:
                    raise OSError("Incomplete preview")
                self.job = {"stage": "preview", "counts": result}
                return
            self.outputs.check_source(root)
            if not root.is_dir() or root.resolve(strict=True) != root:
                raise OSError("Disconnected")
            self.store.save_library(str(root), libraries.state(self.store)["revision"], self.rule)
            self.store.set_meta("personal_import", str(root))
            self.activate(config)
            result = media.scan(config, self.store, only=str(root))
            media.process_pending(self.config, self.store)
            self.outputs.offer(root, self.rule)
            self.store.set_meta("personal_import", "")
            self.job = {"stage": "done", "added": result["added"]}
        except Exception:
            self.job = {"stage": "error", "error": "Check the source for missing or changed files and preview again."}
