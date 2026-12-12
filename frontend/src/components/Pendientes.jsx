const ESTADO = {
  pedir_datos: ["esperando datos", "datos"],
  aprobacion: ["esperando aprobación", "aprobacion"],
  aprobado: ["aprobado", "ok"],
  rechazado: ["rechazado", "rechazo"],
};

function etiqueta(f) {
  return ESTADO[f.espera] || ESTADO[f.cierre] || [f.cierre || "respondido", "neutro"];
}

export default function Pendientes({ lista, actual, verCerrados, onVerCerrados, onNuevo, onAbrir }) {
  return (
    <aside className="lateral">
      <button className="boton boton-primario ancho" onClick={onNuevo}>+ Nuevo diagnóstico</button>
      <div className="lateral-titulo">
        <h2>{verCerrados ? "Diagnósticos" : "Pendientes"}</h2>
        <label className="interruptor">
          <input type="checkbox" checked={verCerrados} onChange={(e) => onVerCerrados(e.target.checked)} />
          ver cerrados
        </label>
      </div>
      {lista.length === 0 ? (
        <p className="vacio">{verCerrados ? "No hay diagnósticos guardados." : "No hay diagnósticos pendientes."}</p>
      ) : (
        <ul className="lista">
          {lista.map((f) => {
            const [texto, clase] = etiqueta(f);
            return (
              <li key={f.thread_id}>
                <button
                  className={"item" + (f.thread_id === actual ? " activo" : "")}
                  onClick={() => onAbrir(f.thread_id)}
                >
                  <span className="item-pregunta">{f.pregunta}</span>
                  <span className="item-pie">
                    <span className={`estado estado-${clase}`}>{texto}</span>
                    <span className="item-fecha">{f.creado.slice(5, 16).replace("T", " ")}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <p className="nota-lateral">Los diagnósticos se guardan en SQLite: también se retoman desde la CLI con <code>--reanudar</code>.</p>
    </aside>
  );
}
