const ORIGEN = { llm: "LLM", reglas: "reglas", guarda: "guarda" };
const ACCION = {
  buscar_manual: "Buscar en el manual",
  buscar_historial: "Buscar en el historial",
  buscar_web: "Buscar en la web",
  pedir_datos: "Pedir datos al técnico",
  responder: "Responder",
};

function Paso({ t }) {
  switch (t.tipo) {
    case "equipo":
      return <><b>Equipo identificado</b><span className="tenue">{t.texto}</span></>;
    case "decision":
      return (
        <>
          <b>
            {t.paso}. {ACCION[t.accion] || t.accion}{" "}
            <span className={`origen origen-${t.origen}`}>{ORIGEN[t.origen] || t.origen}</span>
          </b>
          <span>{t.motivo}</span>
          {(t.consulta || t.pregunta) && <span className="tenue">«{t.consulta || t.pregunta}»</span>}
          {(t.notas || []).map((n) => <span key={n} className="nota">⚑ {n}</span>)}
        </>
      );
    case "resultado":
      return <span className="tenue">→ {t.texto}</span>;
    case "respuesta_tecnico":
      return <><b>Técnico</b><span>{t.texto}</span></>;
    case "fidelidad":
      return <><b>Fidelidad por afirmación</b><span className="tenue">{t.texto}</span></>;
    case "propuesta":
      return <><b>Propuesta v{t.version} <span className={`origen origen-${t.origen}`}>{ORIGEN[t.origen] || t.origen}</span></b><span className="tenue">{t.texto}</span></>;
    case "aprobacion":
      return (
        <>
          <b>Responsable ({t.responsable}): {t.decision}</b>
          {t.comentario && <span>{t.comentario}</span>}
          {t.nota && <span className="nota">⚑ {t.nota}</span>}
        </>
      );
    case "orden":
      return <><b>Orden de trabajo emitida</b><span className="tenue">{t.texto}</span></>;
    default:
      return <span>{t.texto}</span>;
  }
}

export default function Traza({ traza }) {
  return (
    <ol className="traza">
      {traza.map((t, i) => (
        <li key={i} className={`paso paso-${t.tipo}`}>
          <Paso t={t} />
        </li>
      ))}
    </ol>
  );
}
