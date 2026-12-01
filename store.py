"""Camada de persistência: Firebase Firestore (acesso direto) + cache em memória (cache.py).

Coleções: usuarios, animais, adotantes, adocoes, atividades.
Todo registro retornado é um dict que inclui o campo "id" (ID do documento).a
"""
from __future__ import annotations
import os
from cache import CachedStore



class FirestoreStore:
    """Acesso direto ao Firestore."""

    def __init__(self, credentials_path: str = "", credentials_base64: str = ""):
        import os
        import json
        import base64
        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            if credentials_base64:
                # Carrega credenciais diretamente da variável de ambiente
                decoded = base64.b64decode(credentials_base64)
                credentials_info = json.loads(decoded.decode("utf-8"))
                cred = credentials.Certificate(credentials_info)

            elif credentials_path:
                # Mantém compatibilidade com arquivos JSON locais
                cred = credentials.Certificate(credentials_path)

            else:
                # Utiliza credenciais padrão do ambiente
                cred = credentials.ApplicationDefault()

            firebase_admin.initialize_app(cred)

        self.db = firestore.client()

    def list(self, col: str) -> list[dict]:
        return [
            {**d.to_dict(), "id": d.id}
            for d in self.db.collection(col).stream()
        ]

    def create(self, col: str, data: dict) -> dict:
        ref = self.db.collection(col).document()
        payload = {k: v for k, v in data.items() if k != "id"}
        ref.set(payload)
        return {**payload, "id": ref.id}

    def set_fields(self, col: str, doc_id: str, data: dict) -> bool:
        from google.api_core.exceptions import NotFound

        try:
            self.db.collection(col).document(doc_id).update(data)
            return True
        except NotFound:
            return False

    def remove(self, col: str, doc_id: str) -> None:
        self.db.collection(col).document(doc_id).delete()


def make_store(cfg) -> CachedStore:
    return CachedStore(
        FirestoreStore(
            credentials_path=cfg.get("FIREBASE_CREDENTIALS", ""),
            credentials_base64=os.environ.get(
                "FIREBASE_CREDENTIALS_BASE64", ""
            )
        ),
        ttl=cfg.get("CACHE_TTL_SECONDS", 0)
    )
