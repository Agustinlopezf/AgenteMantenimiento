// Resalta las citas del agente: [doc_id, p. N], [historial, caso ID], [web, N] y combinadas con ";".
const CITA = /(\[[^\[\]]*?(?:, p\. ?\d+|historial, caso |web, )[^\[\]]*\])/g;

function claseCita(c) {
  if (c.startsWith("[historial")) return "cita cita-caso";
  if (c.startsWith("[web")) return "cita cita-web";
  return "cita";
}

export function Cita({ texto }) {
  return <span className={claseCita(texto)}>{texto}</span>;
}

// Texto en línea: citas, **negrita** y `código` (todo como nodos React, nunca HTML crudo).
export function EnLinea({ texto }) {
  return (texto || "").split(CITA).map((parte, i) => {
    if (i % 2 === 1) return <Cita key={i} texto={parte} />;
    return parte.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((p, j) => {
      if (p.startsWith("**") && p.endsWith("**") && p.length > 4) return <b key={`${i}-${j}`}>{p.slice(2, -2)}</b>;
      if (p.startsWith("`") && p.endsWith("`") && p.length > 2) return <code key={`${i}-${j}`}>{p.slice(1, -1)}</code>;
      return p;
    });
  });
}

export default function TextoConCitas({ texto, className = "" }) {
  return <span className={"texto " + className}><EnLinea texto={texto} /></span>;
}

// Markdown mínimo de las respuestas del LLM: títulos, listas y párrafos.
export function Markdown({ texto }) {
  const bloques = [];
  let lista = null;
  const cerrarLista = () => { if (lista) { bloques.push(lista); lista = null; } };

  (texto || "").split("\n").forEach((linea) => {
    const l = linea.trim();
    let m;
    if (!l) return cerrarLista();
    if ((m = l.match(/^#{1,6}\s+(.*)$/))) {
      cerrarLista();
      bloques.push({ tipo: "titulo", texto: m[1] });
    } else if ((m = l.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/))) {
      const ordenada = /^\d/.test(l);
      if (!lista || lista.ordenada !== ordenada) { cerrarLista(); lista = { tipo: "lista", ordenada, items: [] }; }
      lista.items.push(m[1]);
    } else {
      cerrarLista();
      bloques.push({ tipo: "parrafo", texto: l });
    }
  });
  cerrarLista();

  return (
    <div className="markdown">
      {bloques.map((b, i) => {
        if (b.tipo === "titulo") return <h4 key={i}><EnLinea texto={b.texto} /></h4>;
        if (b.tipo === "parrafo") return <p key={i}><EnLinea texto={b.texto} /></p>;
        const Lista = b.ordenada ? "ol" : "ul";
        return <Lista key={i}>{b.items.map((t, j) => <li key={j}><EnLinea texto={t} /></li>)}</Lista>;
      })}
    </div>
  );
}
