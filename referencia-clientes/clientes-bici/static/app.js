const $ = (s) => document.querySelector(s);
let clientes = [];
let editando = null;      // documento original del cliente que se edita (null = nuevo)
let porBorrar = null;

async function api(url, opciones = {}) {
  const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opciones });
  if (r.status === 204) return null;
  const datos = await r.json();
  if (!r.ok) throw new Error(datos.error || "Ocurrió un error.");
  return datos;
}

function aviso(texto) {
  const t = $("#toast");
  t.textContent = texto; t.classList.add("ver");
  setTimeout(() => t.classList.remove("ver"), 2200);
}

function pintar() {
  const q = $("#buscar").value.trim().toLowerCase();
  const lista = clientes.filter((c) => [c.documento, c.nombre, c.telefono].join(" ").toLowerCase().includes(q));
  const cuerpo = $("#tabla");
  cuerpo.replaceChildren();
  for (const c of lista) {
    const tr = document.createElement("tr");
    for (const [campo, clase] of [["documento", "num"], ["nombre", "nombre"], ["telefono", "num"]]) {
      const td = document.createElement("td");
      td.className = clase; td.textContent = c[campo] || "—";
      tr.append(td);
    }
    const acc = document.createElement("td");
    acc.className = "acc";
    const editar = Object.assign(document.createElement("button"), { className: "btn mini", textContent: "Editar" });
    const borrar = Object.assign(document.createElement("button"), { className: "btn mini", textContent: "Eliminar" });
    editar.onclick = () => abrirForm(c);
    borrar.onclick = () => pedirBorrar(c);
    acc.append(editar, borrar); tr.append(acc); cuerpo.append(tr);
  }
  $("#vacio").hidden = lista.length > 0;
  $("#contador").textContent = `${lista.length} de ${clientes.length} clientes`;
}

async function cargar() {
  try { clientes = await api("/api/clientes"); pintar(); }
  catch (e) { aviso(e.message); }
}

function abrirForm(c = null) {
  editando = c ? c.documento : null;
  $("#modal-titulo").textContent = c ? "Editar cliente" : "Nuevo cliente";
  const f = $("#form");
  f.documento.value = c?.documento ?? ""; f.nombre.value = c?.nombre ?? ""; f.telefono.value = c?.telefono ?? "";
  $("#error").textContent = "";
  $("#modal").showModal(); f.documento.focus();
}

$("#btn-nuevo").onclick = () => abrirForm();
$("#btn-cancelar").onclick = () => $("#modal").close();
$("#buscar").oninput = pintar;

$("#form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const cuerpo = JSON.stringify({ documento: f.documento.value, nombre: f.nombre.value, telefono: f.telefono.value });
  try {
    if (editando) await api(`/api/clientes/${encodeURIComponent(editando)}`, { method: "PUT", body: cuerpo });
    else await api("/api/clientes", { method: "POST", body: cuerpo });
    $("#modal").close(); aviso(editando ? "Cliente actualizado" : "Cliente guardado"); await cargar();
  } catch (err) { $("#error").textContent = err.message; }
};

function pedirBorrar(c) {
  porBorrar = c;
  $("#confirmar-texto").textContent = `Se eliminará a ${c.nombre} (doc. ${c.documento}). No se puede deshacer.`;
  $("#confirmar").showModal();
}
$("#conf-no").onclick = () => $("#confirmar").close();
$("#conf-si").onclick = async () => {
  try { await api(`/api/clientes/${encodeURIComponent(porBorrar.documento)}`, { method: "DELETE" }); aviso("Cliente eliminado"); }
  catch (e) { aviso(e.message); }
  $("#confirmar").close(); await cargar();
};

cargar();
