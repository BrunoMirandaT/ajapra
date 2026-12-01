"""Camada de persistência.

Duas implementações com a mesma interface:
  - LocalStore:     arquivo JSON (desenvolvimento, testes e demonstração, sem credenciais)
  - FirestoreStore: Firebase Firestore (produção)

Coleções: usuarios, animais, adotantes, adocoes, atividades.
Todo registro retornado é um dict que inclui o campo "id".
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from pathlib import Path

COLLECTIONS = ("usuarios", "animais", "adotantes", "adocoes", "atividades")


class BaseStore:
    def list(self, col: str) -> list[dict]:
        raise NotImplementedError

    def get(self, col: str, doc_id: str) -> dict | None:
        raise NotImplementedError

    def create(self, col: str, data: dict, doc_id: str | None = None) -> dict:
        raise NotImplementedError

    def update(self, col: str, doc_id: str, data: dict) -> dict | None:
        raise NotImplementedError

    def delete(self, col: str, doc_id: str) -> bool:
        raise NotImplementedError

    def bulk_create(self, col: str, items: list[dict]) -> int:
        for item in items:
            item = dict(item)
            self.create(col, item, item.pop("id", None))
        return len(items)

    def clear(self, col: str) -> None:
        for item in self.list(col):
            self.delete(col, item["id"])


class LocalStore(BaseStore):
    def __init__(self, path: str):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write({c: {} for c in COLLECTIONS})

    # -- E/S em disco (escrita atômica) --
    def _read(self) -> dict:
        with open(self.path, encoding="utf-8") as fh:
            db = json.load(fh)
        for c in COLLECTIONS:
            db.setdefault(c, {})
        return db

    def _write(self, db: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(db, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    @staticmethod
    def _new_id() -> str:
        return secrets.token_hex(8)

    # -- Interface --
    def list(self, col):
        with self._lock:
            return [{**v, "id": k} for k, v in self._read()[col].items()]

    def get(self, col, doc_id):
        with self._lock:
            v = self._read()[col].get(doc_id)
            return {**v, "id": doc_id} if v is not None else None

    def create(self, col, data, doc_id=None):
        with self._lock:
            db = self._read()
            doc_id = doc_id or self._new_id()
            db[col][doc_id] = {k: v for k, v in data.items() if k != "id"}
            self._write(db)
            return {**db[col][doc_id], "id": doc_id}

    def update(self, col, doc_id, data):
        with self._lock:
            db = self._read()
            if doc_id not in db[col]:
                return None
            db[col][doc_id].update({k: v for k, v in data.items() if k != "id"})
            self._write(db)
            return {**db[col][doc_id], "id": doc_id}

    def delete(self, col, doc_id):
        with self._lock:
            db = self._read()
            existed = db[col].pop(doc_id, None) is not None
            if existed:
                self._write(db)
            return existed

    def bulk_create(self, col, items):
        with self._lock:
            db = self._read()
            for item in items:
                item = dict(item)
                doc_id = item.pop("id", None) or self._new_id()
                db[col][doc_id] = item
            self._write(db)
            return len(items)

    def clear(self, col):
        with self._lock:
            db = self._read()
            db[col] = {}
            self._write(db)


class FirestoreStore(BaseStore):
    def __init__(self, credentials_path: str = ""):
        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            if credentials_path:
                cred = credentials.Certificate(credentials_path)
            else:  # usa GOOGLE_APPLICATION_CREDENTIALS
                cred = credentials.ApplicationDefault()
            firebase_admin.initialize_app(cred)
        self.db = firestore.client()

    def list(self, col):
        return [{**d.to_dict(), "id": d.id} for d in self.db.collection(col).stream()]

    def get(self, col, doc_id):
        d = self.db.collection(col).document(doc_id).get()
        return {**d.to_dict(), "id": d.id} if d.exists else None

    def create(self, col, data, doc_id=None):
        ref = self.db.collection(col).document(doc_id) if doc_id else self.db.collection(col).document()
        payload = {k: v for k, v in data.items() if k != "id"}
        ref.set(payload)
        return {**payload, "id": ref.id}

    def update(self, col, doc_id, data):
        ref = self.db.collection(col).document(doc_id)
        if not ref.get().exists:
            return None
        ref.update({k: v for k, v in data.items() if k != "id"})
        return self.get(col, doc_id)

    def delete(self, col, doc_id):
        ref = self.db.collection(col).document(doc_id)
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    def bulk_create(self, col, items):
        batch, n = self.db.batch(), 0
        for item in items:
            item = dict(item)
            ref = self.db.collection(col).document(item.pop("id", None) or None)
            batch.set(ref, item)
            n += 1
            if n % 400 == 0:  # limite do Firestore: 500 operações por lote
                batch.commit()
                batch = self.db.batch()
        batch.commit()
        return n


def make_store(cfg) -> BaseStore:
    if cfg["STORE_BACKEND"] == "firestore":
        return FirestoreStore(cfg.get("FIREBASE_CREDENTIALS", ""))
    return LocalStore(cfg["LOCAL_DB_PATH"])
