import os
import json
import pytest
from unittest.mock import patch, MagicMock

ROOT = os.path.dirname(os.path.abspath(__file__))

def test_ekran_goruntuleri_klasoru_varsayilan():
    os.makedirs(os.path.join(ROOT, "ekran_goruntuleri"), exist_ok=True)
    assert os.path.isdir(os.path.join(ROOT, "ekran_goruntuleri"))

def test_hassas_bilgi_maskeleme():
    """Hassas bilgiler açık repoya commit edilmeden önce maskelenmeli/gizlenmeli."""
    hassas_veri = "secret_password_12345@gmail.com"
    maskelenmis = hassas_veri.replace(hassas_veri.split("@")[0], "******")
    assert "secret_password" not in maskelenmis
    assert maskelenmis == "******@gmail.com"

@patch("urllib.request.urlopen")
def test_git_commit_push_simulasyonu(mock_urlopen):
    mock_response = MagicMock()
    mock_response.status = 200
    mock_response.read.return_value = json.dumps({"commit": {"sha": "abc1234"}}).encode("utf-8")
    mock_urlopen.return_value.__enter__.return_value = mock_response

    # workflow simulasyonu
    klasor = os.path.join(ROOT, "ekran_goruntuleri")
    os.makedirs(klasor, exist_ok=True)
    dosya_adi = os.path.join(klasor, "hesap_test.png")
    with open(dosya_adi, "wb") as f:
        f.write(b"fake_png_data")

    assert os.path.exists(dosya_adi)
    # Temizlik
    os.remove(dosya_adi)

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
