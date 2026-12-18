import json

from modules import bateria


def test_decidir_accion():
    assert bateria.decidir_accion(40, 40, 80) == "on"
    assert bateria.decidir_accion(39, 40, 80) == "on"
    assert bateria.decidir_accion(80, 40, 80) == "off"
    assert bateria.decidir_accion(81, 40, 80) == "off"
    assert bateria.decidir_accion(60, 40, 80) == "none"
    assert (
        bateria.decidir_accion(60, 40, 80, temperatura=45, temp_max=42)
        == "off"
    )
    assert (
        bateria.decidir_accion(60, 40, 80, temperatura=41, temp_max=42)
        == "none"
    )


def test_cargar_config(tmp_path):
    ruta = tmp_path / "bateria.env"
    ruta.write_text(
        'BATERIA_MIN=35\n'
        'BATERIA_ON_URL="http://192.168.0.2/rpc/Switch.Set?id=0&on=true"\n'
        "# comentario\n",
        encoding="utf-8",
    )

    datos = bateria.cargar_config(ruta)

    assert datos["BATERIA_MIN"] == "35"
    assert datos["BATERIA_ON_URL"].endswith("id=0&on=true")


def test_controlar_bateria_dry_run(tmp_path):
    llamadas = []

    def activar(url, metodo, timeout):
        llamadas.append((url, metodo, timeout))

    estado = tmp_path / "estado.json"
    accion = bateria.controlar_bateria(
        35,
        40,
        80,
        "on-url",
        "off-url",
        estado_path=estado,
        dry_run=True,
        activar=activar,
    )

    assert accion == "on"
    assert llamadas == []
    assert not estado.exists()


def test_controlar_bateria_on_y_estado(tmp_path):
    llamadas = []

    def activar(url, metodo, timeout):
        llamadas.append((url, metodo, timeout))

    estado = tmp_path / "estado.json"

    assert (
        bateria.controlar_bateria(
            35,
            40,
            80,
            "on-url",
            "off-url",
            estado_path=estado,
            activar=activar,
        )
        == "on"
    )
    assert llamadas == [("on-url", "GET", 5.0)]
    assert json.loads(estado.read_text(encoding="utf-8"))["accion"] == "on"

    # No repite la misma acción.
    assert (
        bateria.controlar_bateria(
            30,
            40,
            80,
            "on-url",
            "off-url",
            estado_path=estado,
            activar=activar,
        )
        == "on"
    )
    assert len(llamadas) == 1

    assert (
        bateria.controlar_bateria(
            85,
            40,
            80,
            "on-url",
            "off-url",
            estado_path=estado,
            activar=activar,
        )
        == "off"
    )
    assert llamadas[-1] == ("off-url", "GET", 5.0)


def test_controlar_bateria_temperatura_maxima(tmp_path):
    llamadas = []

    def activar(url, metodo, timeout):
        llamadas.append(url)

    estado = tmp_path / "estado.json"
    accion = bateria.controlar_bateria(
        60,
        40,
        80,
        "on-url",
        "off-url",
        temperatura=45,
        temp_max=42,
        estado_path=estado,
        activar=activar,
    )

    assert accion == "off"
    assert llamadas == ["off-url"]


def test_controlar_bateria_metodo_post(tmp_path):
    llamadas = []

    def activar(url, metodo, timeout):
        llamadas.append((url, metodo, timeout))

    estado = tmp_path / "estado.json"
    bateria.controlar_bateria(
        35,
        40,
        80,
        "on-url",
        "off-url",
        estado_path=estado,
        on_method="POST",
        activar=activar,
    )

    assert llamadas == [("on-url", "POST", 5.0)]


def test_main_dry_run_sin_urls(tmp_path):
    codigo = bateria.main(
        [
            "--porcentaje",
            "35",
            "--dry-run",
            "--config",
            str(tmp_path / "no-existe.env"),
            "--estado",
            str(tmp_path / "estado.json"),
        ]
    )
    assert codigo == 0


def test_main_umbrales_invalidos(tmp_path):
    codigo = bateria.main(
        [
            "--porcentaje",
            "50",
            "--min",
            "80",
            "--max",
            "40",
            "--config",
            str(tmp_path / "no-existe.env"),
            "--estado",
            str(tmp_path / "estado.json"),
        ]
    )
    assert codigo == 1
