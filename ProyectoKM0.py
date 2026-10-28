"""Punto de entrada provisional: prepara el almacenamiento local."""

from almacenamiento import AlmacenamientoActividad


def main() -> None:
    # La inicialización crea Documentos\InformesActividad si aún no existe.
    almacen = AlmacenamientoActividad()
    ruta_db = almacen.iniciar()
    print(f"Almacenamiento listo: {ruta_db}")


if __name__ == "__main__":
    main()
