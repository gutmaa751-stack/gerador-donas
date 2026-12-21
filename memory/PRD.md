# Permutador de frases
Problema: usuário digita 12 palavras; o sistema gera todas as ordens possíveis em blocos sequenciais de 1000, com navegação na tela e download .txt.
Implementado (2026-12): /api/combos/info, /block, /download (desempacotamento lexicográfico, suporta palavras repetidas); UI React com blocos, navegação, ir-para-bloco, download.
Backlog: histórico de blocos, modo aleatório, frases menores, .csv.
Atualização (2026-12): seletor de frases por arquivo (1.000 / 5.000 / 10.000) via campo block_size; arquivo baixado = bloco_{tamanho}_{n}.txt. Trocar o tamanho reinicia no bloco 1.
