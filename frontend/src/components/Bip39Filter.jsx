import { useEffect, useRef, useState } from "react";
import axios from "axios";
import { Download, FileArchive, Filter, Loader2 } from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const SIZES = [1000, 5000, 10000, 20000, 30000, 50000, 100000];
const label = (n) => `${n / 1000}k`;
const fmt = (n) => Number(n).toLocaleString("pt-BR");
const zipMax = (j) => Math.max(1, Math.min(500, Math.floor(1000000 / j.part_size)));
const PAGE = 50;
const errText = (e) => e.response?.data?.detail?.toString() || "Erro ao filtrar.";

const STORE = "permutador_filter";
const load = () => { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch { return {}; } };

export default function Bip39Filter({ words, shuffle, resetKey }) {
  const saved = useRef(load()).current;
  const [source, setSource] = useState(saved.source ?? "generated");
  const [partSize, setPartSize] = useState(saved.partSize ?? 1000);
  const [parts, setParts] = useState(saved.parts ?? 1);
  const [all, setAll] = useState(saved.all ?? true);
  const [page, setPage] = useState(0);
  const [zipIdx, setZipIdx] = useState(0);
  const [start, setStart] = useState(saved.start ?? 1);
  const [pasted, setPasted] = useState(saved.pasted ?? "");
  const [file, setFile] = useState(null);
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const timer = useRef(null);

  const stop = () => clearInterval(timer.current);
  useEffect(() => stop, []);
  const prevKey = useRef(null);
  useEffect(() => {
    const key = words ? `${words.join(" ")}|${shuffle}` : null;
    if (prevKey.current !== null && key !== null && prevKey.current !== key) { setStart(1); setJob(null); }
    prevKey.current = key;
  }, [words, shuffle]);

  useEffect(() => {
    localStorage.setItem(STORE, JSON.stringify({ source, partSize, parts, all, start, pasted, jobId: job?.id || null }));
  }, [source, partSize, parts, all, start, pasted, job?.id]);

  useEffect(() => {
    if (!saved.jobId) return;
    axios.get(`${API}/bip39/jobs/${saved.jobId}`).then((r) => {
      setJob(r.data);
      if (r.data.status === "running") poll(r.data.id);
    }).catch(() => {});
  }, []); // eslint-disable-line

  const lastReset = useRef(resetKey);
  useEffect(() => {
    if (lastReset.current === resetKey) return;
    lastReset.current = resetKey;
    stop();
    if (job?.status === "running") axios.post(`${API}/bip39/jobs/${job.id}/cancel`).catch(() => {});
    localStorage.removeItem(STORE);
    setSource("generated"); setPartSize(1000); setParts(1); setAll(true); setStart(1); setPasted(""); setFile(null);
    setJob(null); setError(""); setPage(0); setZipIdx(0);
  }, [resetKey]); // eslint-disable-line

  const poll = (id) => {
    stop();
    timer.current = setInterval(async () => {
      try {
        const r = await axios.get(`${API}/bip39/jobs/${id}`);
        setJob(r.data);
        if (r.data.status !== "running") {
          stop();
          if (r.data.status === "done" && r.data.kind === "generated") setStart(r.data.exhausted ? 1 : r.data.next_index);
          if (r.data.status === "done") setZipIdx(0);
          if (r.data.status === "error") setError(r.data.error);
        }
      } catch (e) {
        stop();
        setError(errText(e));
      }
    }, 1000);
  };

  const run = async () => {
    setError("");
    setJob(null);
    setPage(0);
    setZipIdx(0);
    try {
      let r;
      if (source === "generated") {
        if (!words) {
          setError("Gere as combinações acima primeiro.");
          return;
        }
        r = await axios.post(`${API}/bip39/filter-generated`, { words, shuffle, part_size: partSize, parts, start_index: start, all_parts: all });
      } else {
        const fd = new FormData();
        fd.append("part_size", partSize);
        if (file) fd.append("file", file);
        else fd.append("text", pasted);
        r = await axios.post(`${API}/bip39/filter-upload`, fd);
      }
      setJob(r.data);
      if (r.data.status === "running") poll(r.data.id);
    } catch (e) {
      setError(errText(e));
    }
  };

  const cancel = () => job && axios.post(`${API}/bip39/jobs/${job.id}/cancel`);
  const running = job?.status === "running";
  const pct = !job ? 0 : job.mode === "all" ? Math.round((job.chunks_done / Math.max(1, job.chunks_total)) * 100) : job.target ? Math.min(100, Math.round((job.found / job.target) * 100)) : 0;
  const seg = (items, value, set, prefix) => (
    <div className="inline-flex flex-wrap border border-[#1c1a17]">
      {items.map(([v, name]) => (
        <button key={v} data-testid={`${prefix}-${v}`} onClick={() => set(v)} className={`mono text-sm px-4 py-2 ${value === v ? "bg-[#1c1a17] text-[#f4efe6]" : ""}`}>{name}</button>
      ))}
    </div>
  );

  return (
    <section className="mt-16 border-t-2 border-[#1c1a17] pt-10" data-testid="bip39-section">
      <p className="mono text-xs tracking-[0.3em] uppercase text-[#b4442b]">Filtro BIP-39</p>
      <h2 className="serif mt-2 text-3xl sm:text-4xl">Só as frases com checksum válido.</h2>
      <p className="mt-3 max-w-xl text-sm text-[#5b5348]">
        Mantém apenas frases de 12 palavras da lista oficial BIP-39 (inglês) cujo checksum confere. Cerca de 1 em cada 16 frases passa.
      </p>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_1.2fr]">
        <div className="space-y-5">
          <div>
            <p className="mono text-xs text-[#5b5348] mb-2">Origem das frases</p>
            {seg([["generated", "Geradas acima"], ["upload", "Enviar / colar .txt"]], source, (v) => { setSource(v); setError(""); }, "source")}
          </div>
          <div>
            <p className="mono text-xs text-[#5b5348] mb-2">Frases válidas por arquivo</p>
            {seg(SIZES.map((s) => [s, label(s)]), partSize, setPartSize, "part-size")}
            <div className="mt-3 flex items-center gap-2 mono text-xs text-[#5b5348]">
              <span>ou digite (1 a 100.000):</span>
              <input data-testid="part-size-custom" type="number" min={1} max={100000} value={partSize} onChange={(e) => setPartSize(Math.max(1, Math.min(100000, Math.floor(Number(e.target.value)) || 1)))} className="w-32 border border-[#1c1a17] bg-transparent px-2 py-1 mono text-sm text-[#1c1a17]" />
              <span>frases por arquivo</span>
            </div>
          </div>
          {source === "generated" ? (
            <div className="flex flex-wrap gap-6">
              <div>
                <span className="mono text-xs text-[#5b5348]">Quantos arquivos gerar</span>
                <div className="mt-1">{seg([[true, "Todos (filtrar tudo)"], [false, "Quantidade"]], all, setAll, "all-mode")}</div>
              </div>
              {!all && <label className="block">
                <span className="mono text-xs text-[#5b5348]">Quantidade de arquivos</span>
                <input data-testid="parts-input" type="number" min={1} max={10} value={parts} onChange={(e) => setParts(Math.max(1, Math.min(10, Number(e.target.value) || 1)))} className="mt-1 block w-28 border border-[#1c1a17] bg-transparent px-2 py-1 mono text-sm" />
              </label>}
              <label className="block">
                <span className="mono text-xs text-[#5b5348]">Começar na frase nº</span>
                <input data-testid="start-input" type="number" min={1} value={start} onChange={(e) => setStart(Math.max(1, Number(e.target.value) || 1))} className="mt-1 block w-40 border border-[#1c1a17] bg-transparent px-2 py-1 mono text-sm" />
              </label>
            </div>
          ) : (
            <div className="space-y-3">
              <input data-testid="upload-input" type="file" accept=".txt,text/plain" onChange={(e) => setFile(e.target.files?.[0] || null)} className="block mono text-xs" />
              <textarea data-testid="paste-input" rows={5} value={pasted} onChange={(e) => setPasted(e.target.value)} placeholder="ou cole aqui, uma frase por linha" className="w-full border border-[#1c1a17] bg-transparent p-3 mono text-xs outline-none focus:ring-2 focus:ring-[#b4442b]" />
            </div>
          )}
          <div className="flex items-center gap-3">
            <button data-testid="filter-button" disabled={running} onClick={run} className="btn inline-flex items-center gap-2 bg-[#1c1a17] px-6 py-3 text-[#f4efe6] disabled:opacity-50">
              {running ? <Loader2 size={16} className="animate-spin" /> : <Filter size={16} />} {source === "generated" && start > 1 ? "Continuar filtrando" : "Filtrar BIP-39"}
            </button>
            {running && <button data-testid="cancel-button" onClick={cancel} className="mono text-xs underline">cancelar</button>}
          </div>
          {error && <p className="mono text-xs text-[#b4442b]" data-testid="filter-error">{error}</p>}
        </div>

        <div data-testid="filter-result" className="min-h-[14rem]">
          {!job ? (
            <div className="flex h-full min-h-[14rem] items-center justify-center border border-dashed border-[#1c1a17] text-sm text-[#5b5348]" data-testid="filter-empty">Os arquivos válidos aparecem aqui.</div>
          ) : (
            <div>
              {running && (
                <div data-testid="filter-progress">
                  <div className="h-2 w-full border border-[#1c1a17]"><div className="h-full bg-[#b4442b]" style={{ width: `${pct}%` }} /></div>
                  <p className="mt-2 mono text-xs text-[#5b5348]" data-testid="progress-text">
                    {job.mode === "all" ? `${pct}% · ${fmt(job.found)} válidas · ${fmt(job.scanned)} de ${fmt(job.total - job.start_index + 1)} frases analisadas${job.merging ? " · dividindo em arquivos..." : ""}` : `${fmt(job.found)} válidas de ${fmt(job.target)} · ${fmt(job.scanned)} frases analisadas`}
                  </p>
                </div>
              )}
              {job.status === "cancelled" && <p className="mono text-xs" data-testid="filter-cancelled">Cancelado.</p>}
              {job.status === "done" && (
                <div data-testid="filter-done">
                  <p className="mono text-xs text-[#5b5348]" data-testid="filter-summary">
                    {fmt(job.found)} frases válidas de {fmt(job.scanned)} analisadas
                    {job.kind === "generated" && job.exhausted && " · fim das combinações"}
                  </p>
                  {job.parts === 0 ? (
                    <p className="mt-4 text-sm" data-testid="filter-none">Nenhuma frase válida encontrada.</p>
                  ) : (
                    <>
                      <ul className="mt-4 divide-y divide-[#1c1a1714] border border-[#1c1a17]" data-testid="parts-list">
                        {Array.from({ length: Math.min(PAGE, job.parts - page * PAGE) }, (_, i) => page * PAGE + i + 1).map((p) => (
                          <li key={p} className="flex items-center justify-between px-4 py-2">
                            <span className="mono text-sm">bip39_validas_{job.part_size}_{p}.txt</span>
                            <a data-testid={`download-part-${p}`} href={`${API}/bip39/jobs/${job.id}/parts/${p}`} className="btn inline-flex items-center gap-2 border border-[#1c1a17] px-3 py-1 text-xs"><Download size={13} /> Baixar</a>
                          </li>
                        ))}
                      </ul>
                      {job.parts > PAGE && (
                        <div className="mt-2 flex items-center gap-3 mono text-xs" data-testid="parts-pager">
                          <button data-testid="page-prev" disabled={page === 0} onClick={() => setPage(page - 1)} className="border border-[#1c1a17] px-2 py-1 disabled:opacity-40">anterior</button>
                          <span>arquivos {fmt(page * PAGE + 1)} a {fmt(Math.min(job.parts, (page + 1) * PAGE))} de {fmt(job.parts)}</span>
                          <button data-testid="page-next" disabled={(page + 1) * PAGE >= job.parts} onClick={() => setPage(page + 1)} className="border border-[#1c1a17] px-2 py-1 disabled:opacity-40">próxima</button>
                        </div>
                      )}
                      {job.parts > 1 && (() => {
                        const zm = zipMax(job);
                        const zTotal = Math.ceil(job.parts / zm);
                        const zi = Math.min(zipIdx, zTotal - 1);
                        const first = zi * zm + 1;
                        const last = Math.min(job.parts, (zi + 1) * zm);
                        return (
                          <div className="mt-5 border-t border-[#1c1a17] pt-4" data-testid="zip-range">
                            <p className="mono text-xs text-[#5b5348]" data-testid="zip-label">
                              Zip {fmt(zi + 1)} de {fmt(zTotal)} · arquivos {fmt(first)} a {fmt(last)} ({fmt(last - first + 1)} arquivos)
                            </p>
                            <div className="mt-2 flex flex-wrap items-center gap-2">
                              <button data-testid="zip-prev" disabled={zi === 0} onClick={() => setZipIdx(zi - 1)} className="mono text-xs border border-[#1c1a17] px-3 py-2 disabled:opacity-40">anterior</button>
                              <a data-testid="download-zip" href={`${API}/bip39/jobs/${job.id}/zip?first=${first}&last=${last}`} className="btn inline-flex items-center gap-2 bg-[#1c1a17] px-4 py-2 text-sm text-[#f4efe6]"><FileArchive size={15} /> Baixar .zip {fmt(zi + 1)}</a>
                              <button data-testid="zip-next" disabled={zi >= zTotal - 1} onClick={() => setZipIdx(zi + 1)} className="mono text-xs border border-[#1c1a17] px-3 py-2 disabled:opacity-40">próximo</button>
                            </div>
                          </div>
                        );
                      })()}
                    </>
                  )}
                  {job.kind === "generated" && !job.exhausted && (
                    <p className="mt-4 mono text-xs text-[#5b5348]" data-testid="next-hint">Próxima rodada começa na frase nº {fmt(job.next_index)} (já preenchido).</p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
