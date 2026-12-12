import { useState } from "react";
import { api } from "../api.js";
import TextoConCitas, { Cita, Markdown } from "./Citas.jsx";
import { Ejemplos, FormAprobacion, Propuesta } from "./Propuesta.jsx";
import Traza from "./Traza.jsx";

const ESTADO = {
  esperando_datos: ["Esperando datos del técnico", "datos"],
  esperando_aprobacion: ["Esperando aprobación", "aprobacion"],
};
const CIERRE = {
  aprobado: ["Aprobado · OT emitida", "ok"],
  rechazado: ["Rechazado", "rechazo"],
  sin_evidencia: ["Sin evidencia suficiente", "neutro"],
  sin_propuesta: ["Respondido sin propuesta", "neutro"],
};
const VEREDICTO = {
  respaldada: "respaldada",
  cita_corregida: "cita corregida",
  parcial: "parcial",
  no_respaldada: "no respaldada",
  no_verificable: "no verificable",
  cita_invalida: "cita inválida",
};

function Equipo({ e }) {
  if (!e) return null;
  const campos = [
    ["Clase", e.clase_equipo?.replaceAll("_", " ")],
    ["Modelo", e.modelo],
    ["Fabricante", e.fabricante],
    ["Código", e.codigo_falla],
  ];
  return (
    <div className="equipo">
      {campos.map(([k, v]) => (
        <div key={k} className={v ? "" : "falta"}>
          <span>{k}</span>
          <b>{v || "¿?"}</b>
        </div>
      ))}
      {!e.en_corpus && e.clase_equipo && <div className="falta ancho2">No hay manuales indexados para esta clase</div>}
    </div>
  );
}

function PedidoDatos({ d, ocupado, ejecutar }) {
  const [texto, setTexto] = useState("");
  const sugerencias = d.pausa.sugerencias || [];
  const enviar = async (ev) => {
    ev.preventDefault();
    if (await ejecutar("El agente sigue con el diagnóstico…", () => api.datos(d.thread_id, texto))) setTexto("");
  };
  return (
    <section className="tarjeta destacada">
      <h3>❓ {d.pausa.pregunta}</h3>
      <form className="fila" onSubmit={enviar}>
        <input value={texto} onChange={(e) => setTexto(e.target.value)}
               placeholder={sugerencias[0] ? `Ej.: ${sugerencias[sugerencias.length - 1]}` : "Escribí el dato que pide el agente"} autoFocus />
        <button className="boton boton-primario" disabled={ocupado || !texto.trim()}>Responder</button>
      </form>
      {sugerencias.length > 0 && <Ejemplos items={sugerencias} onElegir={setTexto} titulo="Opciones con manual disponible:" />}
    </section>
  );
}

function Fidelidad({ f }) {
  if (!f) return null;
  const marcadas = f.afirmaciones.filter((a) => a.veredicto !== "respaldada");
  return (
    <details className="bloque">
      <summary>Fidelidad por afirmación: <b>{f.resumen}</b></summary>
      <ul className="afirmaciones">
        {f.afirmaciones.map((a, i) => (
          <li key={i}>
            <span className={`veredicto veredicto-${a.veredicto}`}>{VEREDICTO[a.veredicto] || a.veredicto}</span>
            <TextoConCitas texto={a.texto} className="inline" />
            {a.faltantes?.length > 0 && <span className="tenue"> faltan en la fuente: {a.faltantes.join(", ")}</span>}
          </li>
        ))}
      </ul>
      {marcadas.length === 0 && <p className="tenue">Todas las afirmaciones están respaldadas por la página citada.</p>}
    </details>
  );
}

function Evidencia({ items }) {
  if (!items.length) return null;
  const tipo = { manual: "Manual", historial: "Historial", web: "Web (no verificada)" };
  return (
    <details className="bloque">
      <summary>Evidencia recuperada ({items.length})</summary>
      <table className="evidencia">
        <tbody>
          {items.map((h, i) => (
            <tr key={i}>
              <td><span className="tenue">{tipo[h.tipo]}</span></td>
              <td><Cita texto={h.cita} /></td>
              <td>{h.titulo}{h.detalle && <span className="tenue"> · {h.detalle}</span>}</td>
              <td className="num">{h.score ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function Tiempos({ t }) {
  const f = (k, dec = 1) => `${(t[k] || 0).toFixed(dec)} s`;
  return (
    <p className="tiempos">
      router {f("router_s")} · retrieval {f("retrieve_s", 2)} · LLM {f("llm_s")} · propuesta {f("propuesta_s")}
    </p>
  );
}

function Cierre({ d }) {
  if (d.cierre === "aprobado" && d.orden) {
    return (
      <section className="tarjeta exito">
        <h3>✔ Orden de trabajo {d.orden.ot_id}</h3>
        <p className="tenue">Aprobada por {d.aprobacion?.responsable}. Archivos: {d.orden.md} · {d.orden.json}</p>
        <pre className="orden">{d.orden.texto}</pre>
      </section>
    );
  }
  if (d.cierre === "rechazado") {
    return (
      <section className="tarjeta rechazo">
        <h3>✘ Propuesta rechazada por {d.aprobacion?.responsable}</h3>
        {d.aprobacion?.comentario && <p>{d.aprobacion.comentario}</p>}
      </section>
    );
  }
  return null;
}

export default function Diagnostico({ d, ocupado, ejecutar }) {
  const [etiqueta, clase] = ESTADO[d.estado] || CIERRE[d.cierre] || ["Respondido", "neutro"];
  const decidir = (decision, comentario, responsable) =>
    ejecutar(
      decision === "modificar" ? "El agente rehace la propuesta…" : "Registrando la decisión…",
      () => api.aprobacion(d.thread_id, decision, comentario, responsable),
    );

  return (
    <div className="diagnostico">
      <section className="tarjeta">
        <div className="cabecera-diag">
          <div>
            <span className="tenue">Diagnóstico {d.thread_id} · {d.creado.replace("T", " ")}</span>
            <h2>{d.pregunta}</h2>
          </div>
          <span className={`estado estado-${clase}`}>{etiqueta}</span>
        </div>
        <Equipo e={d.equipo} />
        {d.avisos.length > 0 && (
          <ul className="avisos">{d.avisos.map((a, i) => <li key={i}>⚠ {a}</li>)}</ul>
        )}
      </section>

      {d.estado === "esperando_datos" && <PedidoDatos key={d.traza.length} d={d} ocupado={ocupado} ejecutar={ejecutar} />}

      <div className="columnas">
        <div className="col-principal">
          {d.respuesta && (
            <section className="tarjeta">
              <h3>Diagnóstico</h3>
              <Markdown texto={d.respuesta} />
              {d.fuentes.length > 0 && (
                <div className="fuentes">
                  <b>Fuentes</b>
                  <ul>{d.fuentes.map((f) => <li key={f}><TextoConCitas texto={f} className="inline" /></li>)}</ul>
                </div>
              )}
              <Fidelidad f={d.fidelidad} />
              <Evidencia items={d.evidencia} />
              <Tiempos t={d.tiempos} />
            </section>
          )}

          {d.propuesta && d.cierre !== "sin_propuesta" && (
            <section className={"tarjeta" + (d.estado === "esperando_aprobacion" ? " destacada" : "")}>
              <h3 className="sobretitulo">
                Propuesta de intervención{d.estado === "esperando_aprobacion" && " · pendiente de aprobación"}
              </h3>
              <Propuesta p={d.propuesta} />
              {d.estado === "esperando_aprobacion" && (
                <FormAprobacion key={d.propuesta.version} pausa={d.pausa} ocupado={ocupado} onDecidir={decidir} />
              )}
            </section>
          )}

          <Cierre d={d} />
        </div>

        <aside className="tarjeta col-traza">
          <h3>Traza del agente</h3>
          <Traza traza={d.traza} />
        </aside>
      </div>
    </div>
  );
}
