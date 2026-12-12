import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Diagnostico from "./components/Diagnostico.jsx";
import NuevaConsulta from "./components/NuevaConsulta.jsx";
import Pendientes from "./components/Pendientes.jsx";

export default function App() {
  const [info, setInfo] = useState(null);
  const [lista, setLista] = useState([]);
  const [verCerrados, setVerCerrados] = useState(false);
  const [diag, setDiag] = useState(null);
  const [ocupado, setOcupado] = useState("");
  const [error, setError] = useState("");

  const refrescarLista = useCallback(() => {
    api.listar(verCerrados).then(setLista).catch(() => {});
  }, [verCerrados]);

  useEffect(() => {
    api.estado().then(setInfo).catch((e) => setError(e.message));
    const id = window.location.hash.slice(1);  // #<thread_id>: recargar la página no pierde el diagnóstico
    if (id) api.ver(id).then(setDiag).catch(() => { window.location.hash = ""; });
  }, []);
  useEffect(() => {
    const id = diag?.thread_id || "";
    if (window.location.hash.slice(1) !== id) history.replaceState(null, "", id ? `#${id}` : window.location.pathname);
  }, [diag?.thread_id]);
  useEffect(refrescarLista, [refrescarLista]);

  // Ejecuta una acción contra el agente (puede tardar: LLM local) y muestra el resultado.
  const ejecutar = async (mensaje, accion) => {
    setOcupado(mensaje);
    setError("");
    try {
      setDiag(await accion());
      refrescarLista();
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setOcupado("");
    }
  };

  return (
    <div className="app">
      <header className="barra">
        <div className="marca">
          <span className="logo" aria-hidden>⚙</span>
          <div>
            <h1>Agente de troubleshooting</h1>
            <p>Diagnóstico de fallas con manuales del fabricante e historial · aprobación humana</p>
          </div>
        </div>
        {info && (
          <div className="chips">
            <span className="chip">LLM: {info.modelo}</span>
            <span className="chip">corpus: {info.corpus}</span>
            {info.busqueda_web && <span className="chip chip-alerta">búsqueda web activa</span>}
          </div>
        )}
      </header>

      {info?.avisos?.length > 0 && (
        <div className="avisos-arranque">
          {info.avisos.map((a) => (
            <div key={a}>⚠ {a}</div>
          ))}
        </div>
      )}

      <div className="cuerpo">
        <Pendientes
          lista={lista}
          actual={diag?.thread_id}
          verCerrados={verCerrados}
          onVerCerrados={setVerCerrados}
          onNuevo={() => { setDiag(null); setError(""); }}
          onAbrir={(id) => ejecutar("Cargando diagnóstico…", () => api.ver(id))}
        />

        <main className="principal">
          {error && (
            <div className="error" role="alert">
              {error}
              <button className="cerrar" onClick={() => setError("")} aria-label="Cerrar">×</button>
            </div>
          )}
          {diag ? (
            <Diagnostico d={diag} ocupado={!!ocupado} ejecutar={ejecutar} />
          ) : (
            <NuevaConsulta
              ocupado={!!ocupado}
              onEnviar={(p) => ejecutar("El agente está analizando la consulta…", () => api.crear(p))}
            />
          )}
        </main>
      </div>

      {ocupado && (
        <div className="ocupado" role="status">
          <div className="spinner" />
          <span>{ocupado}</span>
          <small>Con el LLM local puede tardar hasta un minuto.</small>
        </div>
      )}
    </div>
  );
}
