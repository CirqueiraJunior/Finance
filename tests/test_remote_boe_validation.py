from pathlib import Path

from app.services.remote_services import RemoteBOEService


def test_remote_validation_preserves_uploaded_local_path(tmp_path):
    local_path = tmp_path / "BOE - 10.26.xlsx"
    remote_path = Path("remote-temporary") / local_path.name

    class API:
        def __init__(self):
            self.uploaded = None

        def upload(self, endpoint, path):
            self.uploaded = (endpoint, path)
            return {
                "caminho_arquivo": str(remote_path),
                "nome_arquivo": local_path.name,
                "hash_arquivo": "validated-hash",
                "periodo_ano": 2026,
                "periodo_mes": 10,
                "linhas": [],
                "inconsistencias": [],
                "quantidade_consolidada": 0,
                "valor_consolidado": None,
            }

    api = API()
    result = RemoteBOEService(api).validate_file(local_path)

    assert api.uploaded == ("/api/v1/boe/validate", str(local_path))
    assert result.caminho_arquivo == local_path
    assert result.caminho_arquivo != remote_path
    assert result.hash_arquivo == "validated-hash"
    assert (result.periodo_ano, result.periodo_mes) == (2026, 10)
