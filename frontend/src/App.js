import { useState } from "react";
import "@/App.css";
import axios from "axios";
import { Download, ChevronLeft, ChevronRight, Shuffle } from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const SIZES = [1000, 5000, 10000, 20000, 30000, 50000, 100000];
const PREVIEW_LIMIT = 1000;
const label = (n) => `${n / 1000}k`;
const fmt = (n) => BigInt(n).toLocaleString("pt-BR");

export default function App() {
  const [text, setText] = useState("");
  const [words, setWords] = useState(null);
  const [info, setInfo] = useState(null);
  const [block, setBlock] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [size, setSize] = useState(1000);
  const [shuffle, setShuffle] = useState(true);

  const count = text.trim() ? text.trim().split(/\s+/).length : 0;

  const loadBlock = async (w, b, sz = size, sh = shuffle) => {
    setLoading(true);
    setError("");
    try {
      const r = await axios.post(`${API}/combos/block`, { words: w, block: b, block_size: sz, shuffle: sh });
      setData(r.data);
      setBlock(b);
    } catch (e) {
      setError(e.response?.data?.detail?.toString() || "Erro ao gerar bloco.");
    }
    setLoading(false);
  };

  const changeSize = async (sz) => {
    setSize(sz);
    if (!words) return;
    try {
      const r = await axios.post(`${API}/combos/info`, { words, block_size: sz });
      setInfo(r.data);
      await loadBlock(words, 1, sz);
    } catch (e) {
      setError(e.response?.data?.detail?.toString() || "Erro ao calcular.");
    }
  };

  const changeMode = async (sh) => {
    setShuffle(sh);
    if (words) await loadBlock(words, 1, size, sh);
  };

  const generate = async () => {
    const w = text.trim().split(/\s+/);
    if (w.length !== 12) {
      setError("Informe exatamente 12 palavras.");
      return;
    }
    setError("");
    try {
      const r = await axios.post(`${API}/combos/info`, { words: w, block_size: size });
      setWords(w);
      setInfo(r.data);
      await loadBlock(w, 1);
    } catch (e) {
      setError(e.response?.data?.detail?.toString() || "Erro ao calcular.");
    }
  };

  const download = async () => {
    const r = await axios.post(`${API}/combos/download`, { words, block, block_size: size, shuffle }, { responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `bloco_${size}_${block}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const totalBlocks = info ? Number(info.total_blocks) : 1;

  return (
    <div className="min-h-screen paper">
      <div className="mx-auto max-w-5xl px-6 py-14">
        <p className="mono text-xs tracking-[0.3em] uppercase text-[#b4442b]" data-testid="app-eyebrow">Permutador de frases</p>
        <h1 className="serif mt-3 text-4xl sm:text-5xl lg:text-6xl leading-[1.05] max-w-3xl" data-testid="app-title">
          Doze palavras, <em>centenas de milhões</em> de ordens.
        </h1>
        <p className="mt-5 max-w-xl text-[#5b5348]">
          Digite 12 palavras. O sistema monta todas as frases possíveis em arquivos do tamanho que você escolher, bem misturadas do início ao fim, sem repetir nenhuma.
        </p>

        <div className="mt-10 grid gap-8 lg:grid-cols-[1fr_1.4fr]">
          <section>
            <textarea
              data-testid="words-input"
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={6}
              placeholder="estou querendo salvar tudo nesse mundo perdido contudo vivemos perdido diretamente feliz"
              className="w-full border border-[#1c1a17] bg-transparent p-4 mono text-sm outline-none focus:ring-2 focus:ring-[#b4442b]"
            />
            <div className="mt-2 flex items-center justify-between mono text-xs text-[#5b5348]">
              <span data-testid="word-counter" className={count === 12 ? "text-[#2f6b3f]" : ""}>{count} / 12 palavras</span>
              {error && <span data-testid="error-message" className="text-[#b4442b]">{error}</span>}
            </div>
            <div className="mt-5" data-testid="size-selector">
              <p className="mono text-xs text-[#5b5348] mb-2">Frases por arquivo</p>
              <div className="inline-flex flex-wrap border border-[#1c1a17]">
                {SIZES.map((sz) => (
                  <button
                    key={sz}
                    data-testid={`size-option-${sz}`}
                    onClick={() => changeSize(sz)}
                    className={`mono text-sm px-4 py-2 ${size === sz ? "bg-[#1c1a17] text-[#f4efe6]" : ""}`}
                  >
                    {label(sz)}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-5" data-testid="mode-selector">
              <p className="mono text-xs text-[#5b5348] mb-2">Ordem das frases</p>
              <div className="inline-flex border border-[#1c1a17]">
                {[[true, "Embaralhado"], [false, "Sequencial"]].map(([val, name]) => (
                  <button
                    key={name}
                    data-testid={`mode-option-${val ? "shuffle" : "sequential"}`}
                    onClick={() => changeMode(val)}
                    className={`mono text-sm px-4 py-2 ${shuffle === val ? "bg-[#1c1a17] text-[#f4efe6]" : ""}`}
                  >
                    {name}
                  </button>
                ))}
              </div>
            </div>
            <button
              data-testid="generate-button"
              onClick={generate}
              className="btn mt-6 inline-flex items-center gap-2 bg-[#1c1a17] px-6 py-3 text-[#f4efe6]"
            >
              <Shuffle size={16} /> Gerar combinações
            </button>
            {info && (
              <dl className="mt-8 space-y-3 border-t border-[#1c1a17] pt-5 text-sm" data-testid="info-panel">
                <div className="flex justify-between"><dt>Total de frases</dt><dd className="mono" data-testid="total-combos">{fmt(info.total)}</dd></div>
                <div className="flex justify-between"><dt>Total de arquivos de {fmt(size)}</dt><dd className="mono" data-testid="total-blocks">{fmt(info.total_blocks)}</dd></div>
                {info.repeated_words.length > 0 && (
                  <p className="text-xs text-[#5b5348]" data-testid="repeated-note">
                    Palavra repetida: {info.repeated_words.join(", ")}. Frases idênticas são contadas só uma vez.
                  </p>
                )}
              </dl>
            )}
          </section>

          <section className="min-h-[24rem]">
            {data ? (
              <div data-testid="block-panel">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1c1a17] pb-3">
                  <div className="flex items-center gap-2">
                    <button data-testid="prev-block-button" disabled={block <= 1 || loading} onClick={() => loadBlock(words, block - 1)} className="icon-btn"><ChevronLeft size={18} /></button>
                    <span className="serif text-xl" data-testid="block-label">Bloco {fmt(block)}</span>
                    <button data-testid="next-block-button" disabled={block >= totalBlocks || loading} onClick={() => loadBlock(words, block + 1)} className="icon-btn"><ChevronRight size={18} /></button>
                    <input
                      data-testid="goto-block-input"
                      type="number"
                      min={1}
                      placeholder="ir p/ bloco"
                      className="ml-2 w-28 border border-[#1c1a17] bg-transparent px-2 py-1 mono text-xs"
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && Number(e.target.value) >= 1) loadBlock(words, Number(e.target.value));
                      }}
                    />
                  </div>
                  <button data-testid="download-button" onClick={download} className="btn inline-flex items-center gap-2 border border-[#1c1a17] px-4 py-2 text-sm">
                    <Download size={15} /> Baixar .txt
                  </button>
                </div>
                <p className="mt-2 mono text-xs text-[#5b5348]">
                  Frases {fmt(data.start_index)} a {fmt(data.start_index + data.phrases.length - 1)}
                  {data.phrases.length > PREVIEW_LIMIT && ` (mostrando as primeiras ${fmt(PREVIEW_LIMIT)}; o arquivo .txt tem todas)`}
                </p>
                <ol className="mt-3 max-h-[28rem] overflow-y-auto pr-2 mono text-xs leading-6" data-testid="phrases-list">
                  {data.phrases.slice(0, PREVIEW_LIMIT).map((p, i) => (
                    <li key={i} className="flex gap-3 border-b border-[#1c1a1714] py-1">
                      <span className="w-12 shrink-0 text-right text-[#9b9183]">{data.start_index + i}</span>
                      <span>{p}</span>
                    </li>
                  ))}
                </ol>
              </div>
            ) : (
              <div className="flex h-full min-h-[24rem] items-center justify-center border border-dashed border-[#1c1a17] text-sm text-[#5b5348]" data-testid="empty-state">
                Os blocos aparecem aqui.
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
