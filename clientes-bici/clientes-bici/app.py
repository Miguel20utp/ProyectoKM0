from flask import Flask, jsonify, request, render_template
from storage import crear_storage, limpiar, ErrorCliente

app = Flask(__name__)
db = crear_storage()


@app.errorhandler(ErrorCliente)
def error_cliente(e):
    return jsonify(error=e.mensaje), e.codigo


@app.get("/")
def inicio():
    return render_template("index.html")


@app.get("/api/clientes")
def listar():
    return jsonify(db.listar())


@app.post("/api/clientes")
def crear():
    return jsonify(db.crear(limpiar(request.get_json(force=True)))), 201


@app.put("/api/clientes/<doc>")
def actualizar(doc):
    return jsonify(db.actualizar(doc, limpiar(request.get_json(force=True))))


@app.delete("/api/clientes/<doc>")
def borrar(doc):
    db.borrar(doc)
    return "", 204


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
