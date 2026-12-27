import { useEffect, useState } from "react";
import "@/App.css";
import axios from "axios";
import { Shuffle, Eraser } from "lucide-react";
import Bip39Filter from "@/components/Bip39Filter";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const PREVIEW_LIMIT = 200;
const STORE = "permutador_app";
const fmt = (n) => BigInt(n).toLocaleString("pt-BR");

export default function App() {
  const saved = (() => { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch { return {}; } })();
  const [text, setText] = useState(saved.text || "");
  const [words, setWords] = useState(null);
  const [info, setInfo] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [shuffle, setShuffle] = useState(saved.shuffle ?? true);
  const [resetKey, setResetKey] = useState(0);

  const count = text.trim() ? text.trim().split(/\s+/).length : 0;

  const load = async (w, sh) => {
    const r = await axios.post(`${API}/combos/block`, { words: w, block: 1, block_size: 1000, shuffle: sh });
    setData(r.data);
  };

  const changeMode = async (sh) => {
    setShuffle(sh);
    if (words) await load(words, sh);
  };

  useEffect(() => { localStorage.setItem(STORE, JSON.stringify({ text, shuffle })); }, [text, shuffle]);
  useEffect(() => { if (saved.text && saved.text.trim().split(/\s+/).length === 12) generate(saved.shuffle ?? true); }, []); // eslint-disable-line

  const clearAll = () => {
    localStorage.removeItem(STORE);
    setText(""); setWords(null); setInfo(null); setData(null); setError(""); setShuffle(true);
    setResetKey((k) => k + 1);
  };

  const generate = async (sh = shuffle) => {
    const w = text.trim().split(/\s+/);
    if (w.length !== 12) {
      setError("Informe exatamente 12 palavras.");
      return;
    }
    setError("");
    try {
      const r = await axios.post(`${API}/combos/info`, { words: w });
      setWords(w);
      setInfo(r.data);
      await load(w, sh);
    } catch (e) {
      setError(e.response?.data?.detail?.toString() || "Erro ao calcular.");
    }
  };

  return (
    <div className="min-h-screen paper">
      <div className="mx-auto max-w-5xl px-6 py-14">
        <p className="mono text-xs tracking-[0.3em] uppercase text-[#b4442b]" data-testid="app-eyebrow">Permutador de frases</p>
        <h1 className="serif mt-3 text-4xl sm:text-5xl lg:text-6xl leading-[1.05] max-w-3xl" data-testid="app-title">
          Doze palavras, <em>centenas de milhões</em> de ordens.
        </h1>
        <p className="mt-5 max-w-xl text-[#5b5348]">
          Digite 12 palavras. O sistema monta internamente todas as frases possíveis, bem misturadas, sem repetir nenhuma. Embaixo você filtra só as que têm checksum BIP-39 válido e baixa em arquivos de 1k a 100k.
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
            <div className="flex flex-wrap gap-2">
            <button
              data-testid="generate-button"
              onClick={() => generate()}
              className="btn mt-6 inline-flex items-center gap-2 bg-[#1c1a17] px-6 py-3 text-[#f4efe6]"
            >
              <Shuffle size={16} /> Gerar combinações
            </button>
            <button data-testid="clear-button" onClick={clearAll} className="btn mt-6 inline-flex items-center gap-2 border border-[#1c1a17] px-6 py-3">
              <Eraser size={16} /> Limpar tudo
            </button>
            </div>
            {info && (
              <dl className="mt-8 space-y-3 border-t border-[#1c1a17] pt-5 text-sm" data-testid="info-panel">
                <div className="flex justify-between"><dt>Total de frases (arquivo único, só interno)</dt><dd className="mono" data-testid="total-combos">{fmt(info.total)}</dd></div>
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
                <p className="border-b border-[#1c1a17] pb-3 serif text-xl" data-testid="block-label">Amostra do arquivo único</p>
                <p className="mt-2 mono text-xs text-[#5b5348]">
                  Mostrando as primeiras {fmt(Math.min(PREVIEW_LIMIT, data.phrases.length))} de {fmt(info.total)} frases. Use o filtro abaixo para baixar.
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
                A amostra aparece aqui.
              </div>
            )}
          </section>
        </div>
        <Bip39Filter words={words} shuffle={shuffle} resetKey={resetKey} />
      </div>
    </div>
  );
}
