import { useState } from "react";

const EJEMPLOS = [
  "el variador del pozo para por sobretensión en el bus",
  "el PowerFlex 700 paró por F5 OverVoltage",
  "el PowerFlex 755 marca F12 HW OverCurrent al arrancar",
  "el caudalímetro FLUXUS no tiene señal",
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
          placeholder="Ej.: el variador del pozo para por sobretensión en el bus"
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) enviar(e); }}
          autoFocus
        />
        <div className="acciones">
          <span className="ayuda-tecla">Ctrl + Enter para enviar</span>
          <button className="boton boton-primario" disabled={ocupado || !texto.trim()}>Diagnosticar</button>
        </div>
      </form>
      <div className="ejemplos">
        <span>Ejemplos:</span>
        {EJEMPLOS.map((e) => (
          <button key={e} className="chip chip-boton" onClick={() => setTexto(e)}>{e}</button>
        ))}
      </div>
    </section>
  );
}
