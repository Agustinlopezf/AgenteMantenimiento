async function pedir(ruta, opciones = {}) {
  const r = await fetch(ruta, {
    headers: { "Content-Type": "application/json" },
    ...opciones,
  });
  const cuerpo = await r.json().catch(() => null);
  if (!r.ok) {
    const detalle = cuerpo?.detail;
    const mensaje = Array.isArray(detalle)
      ? detalle.map((d) => d.msg).join("; ")
      : detalle || `Error ${r.status}`;
    throw new Error(mensaje);
  }
  return cuerpo;
}

const post = (ruta, datos) => pedir(ruta, { method: "POST", body: JSON.stringify(datos) });

export const api = {
  estado: () => pedir("/api/estado"),
  listar: (todos) => pedir(`/api/diagnosticos${todos ? "?todos=true" : ""}`),
  ver: (id) => pedir(`/api/diagnosticos/${id}`),
  crear: (pregunta) => post("/api/diagnosticos", { pregunta }),
  datos: (id, texto) => post(`/api/diagnosticos/${id}/datos`, { texto }),
  aprobacion: (id, decision, comentario, responsable) =>
    post(`/api/diagnosticos/${id}/aprobacion`, { decision, comentario, responsable }),
};
