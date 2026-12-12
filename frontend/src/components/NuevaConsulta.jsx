import { useState } from "react";

// Consultas de ejemplo sobre los equipos del corpus de demo (un clic las copia al campo).
const EJEMPLOS = [
  { texto: "el variador del pozo para por falla F5, sobretensión en el bus", nota: "falta el modelo: el agente lo pide" },
  { texto: "el PowerFlex 755 marca F12 HW OverCurrent al arrancar", nota: "consulta completa" },
  { texto: "el PowerFlex 700 paró por F5 OverVoltage", nota: "consulta completa" },
  { texto: "el caudalímetro FLUXUS no tiene señal", nota: "otro tipo de equipo" },
];

export default function NuevaConsulta({ ocupado, onEnviar }) {
  const [texto, setTexto] = useState("");
  const enviar = (e) => {
    e.preventDefault();
    if (texto.trim()) onEnviar(texto.trim());
  };
  return (
    <section className="tarjeta nueva">
      <h2>¿Qué le pasa al equipo?</h2>
      <p className="ayuda">
        Describí el síntoma como lo dirías en campo: equipo, modelo y código de falla si los tenés.
        Si falta algo, el agente lo pregunta.
      </p>
      <form onSubmit={enviar}>
        <textarea
          rows={4}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder="Describí la falla o elegí uno de los ejemplos de abajo"
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) enviar(e); }}
          autoFocus
        />
        <div className="acciones">
          <span className="ayuda-tecla">Ctrl + Enter para enviar</span>
          <button className="boton boton-primario" disabled={ocupado || !texto.trim()}>Diagnosticar</button>
        </div>
      </form>
      <div className="ejemplos-iniciales">
        <span>Ejemplos (clic para usarlos):</span>
        {EJEMPLOS.map((e) => (
          <button key={e.texto} className="ejemplo" onClick={() => setTexto(e.texto)}>
            <span>{e.texto}</span>
            <small>{e.nota}</small>
          </button>
        ))}
      </div>
    </section>
  );
}
