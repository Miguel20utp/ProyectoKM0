"""Punto de entrada único de Taller Bicicletas."""

def run() -> int:
    # main() owns the single lock acquisition for both official entry points.
    # Keeping this wrapper free of its own lock avoids acquiring it twice.
    from taller_bicicletas.main import main
    return main()


if __name__ == "__main__":
    raise SystemExit(run())
