import { useState } from "react";
import { Cita } from "./Citas.jsx";

export function Propuesta({ p }) {
  return (
    <div className="propuesta">
      <div className="propuesta-cabecera">
        <h3>{p.resumen || "Propuesta de intervención"}</h3>
        <span className={`prioridad prioridad-${p.prioridad}`}>prioridad {p.prioridad}</span>
        <span className="tenue">versión {p.version}</span>
      </div>

      {p.seguridad?.length > 0 && (
        <div className="seguridad">
          <b>⚠ Seguridad previa</b>
          <ul>{p.seguridad.map((s) => <li key={s}>{s}</li>)}</ul>
        </div>
      )}

      <b>Verificaciones</b>
      <ol className="verificaciones">
        {p.verificaciones.map((v, i) => (
          <li key={i}><span>{v.accion}</span> <Cita texto={v.cita} /></li>
        ))}
      </ol>

      <b>Intervención propuesta</b>
      <p>{p.intervencion || "—"}</p>

      {p.escalar && (
        <div className="escalar"><b>Escalar:</b> {p.motivo_escalamiento || "requiere especialista"}</div>
      )}
      {p.indicaciones_responsable?.length > 0 && (
        <p className="tenue">Cambios pedidos por el responsable: {p.indicaciones_responsable.join(" · ")}</p>
      )}
      {p.descartadas?.length > 0 && (
        <details>
          <summary>{p.descartadas.length} verificación(es) descartada(s) por cita no verificable</summary>
          <ul className="descartadas">
            {p.descartadas.map((v, i) => (
              <li key={i}>{v.accion} <Cita texto={v.cita} /> <span className="tenue">({v.motivo})</span></li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

const RESPONSABLE = "responsable";

// Textos de ejemplo para quien prueba sin conocer el dominio: un clic los copia al campo.
const EJEMPLOS = {
  responsable: ["J. Pérez (supervisor de mantenimiento)"],
  aprobar: ["Coordinar la parada del equipo con producción", "Registrar los valores medidos en la orden"],
  modificar: [
    "Agregar como primer paso medir la tensión de alimentación",
    "Priorizar las verificaciones que no requieren detener el equipo",
    "Agregar registrar los parámetros actuales antes de cambiarlos",
  ],
  rechazar: [
    "El equipo ya fue revisado por el fabricante esta semana",
    "Faltan datos de campo: repetir el diagnóstico con el código de falla",
  ],
};

export function Ejemplos({ items, onElegir, titulo = "Ejemplos:" }) {
  return (
    <div className="ejemplos">
      <span>{titulo}</span>
      {items.map((e) => (
        <button key={e} type="button" className="chip chip-boton" onClick={() => onElegir(e)}>{e}</button>
      ))}
    </div>
  );
}

export function FormAprobacion({ pausa, ocupado, onDecidir }) {
  const [responsable, setResponsable] = useState(() => localStorage.getItem(RESPONSABLE) || "");
  const [comentario, setComentario] = useState("");
  const [modo, setModo] = useState(null); // null | "modificar" | "rechazar"

  const decidir = async (decision) => {
    localStorage.setItem(RESPONSABLE, responsable.trim());
    if (await onDecidir(decision, comentario.trim(), responsable.trim())) {
      setComentario("");
      setModo(null);
    }
  };
  const sinNombre = !responsable.trim();

  return (
    <div className="aprobacion">
      <h3>Decisión del responsable</h3>
      <p className="ayuda">Nada se ejecuta sin aprobación. Si aprobás, se emite una orden de trabajo (simulada).</p>
      <label>
        Responsable que decide
        <input value={responsable} onChange={(e) => setResponsable(e.target.value)} placeholder="Nombre y apellido" />
      </label>
      {!responsable.trim() && <Ejemplos items={EJEMPLOS.responsable} onElegir={setResponsable} />}
      <label>
        {modo === "modificar" ? "¿Qué hay que cambiar?" : modo === "rechazar" ? "Motivo del rechazo" : "Comentario (opcional)"}
        <textarea rows={2} value={comentario} onChange={(e) => setComentario(e.target.value)} />
      </label>
      <Ejemplos items={EJEMPLOS[modo || "aprobar"]} onElegir={setComentario} />
      <div className="acciones">
        {modo ? (
          <>
            <button className="boton" onClick={() => setModo(null)} disabled={ocupado}>Cancelar</button>
            <button
              className={modo === "rechazar" ? "boton boton-peligro" : "boton boton-primario"}
              disabled={ocupado || sinNombre || (modo === "modificar" && !comentario.trim())}
              onClick={() => decidir(modo)}
            >
              {modo === "rechazar" ? "Confirmar rechazo" : "Pedir nueva versión"}
            </button>
          </>
        ) : (
          <>
            <button className="boton boton-peligro-suave" disabled={ocupado} onClick={() => setModo("rechazar")}>Rechazar</button>
            <button
              className="boton"
              disabled={ocupado || !pausa.puede_modificar}
              title={pausa.puede_modificar ? "" : "Ya se modificó el máximo de veces"}
              onClick={() => setModo("modificar")}
            >
              Modificar
            </button>
            <button className="boton boton-ok" disabled={ocupado || sinNombre} onClick={() => decidir("aprobar")}>
              Aprobar y emitir OT
            </button>
          </>
        )}
      </div>
      {sinNombre && <p className="tenue">Indicá quién decide para habilitar la aprobación.</p>}
    </div>
  );
}
