# Permutador de frases
Problema: usuário digita 12 palavras; o sistema gera todas as ordens possíveis em blocos sequenciais de 1000, com navegação na tela e download .txt.
Implementado (2026-12): /api/combos/info, /block, /download (desempacotamento lexicográfico, suporta palavras repetidas); UI React com blocos, navegação, ir-para-bloco, download.
Backlog: histórico de blocos, modo aleatório, frases menores, .csv.
Atualização (2026-12): seletor de frases por arquivo (1.000 / 5.000 / 10.000) via campo block_size; arquivo baixado = bloco_{tamanho}_{n}.txt. Trocar o tamanho reinicia no bloco 1.
Atualização (2026-12): modo "Embaralhado" (padrão) via shuffle=true — permutação bijetiva (Feistel + cycle-walking, semente derivada das palavras) sobre o índice; sem repetição, cobertura total, acesso direto a qualquer bloco. "Sequencial" mantém a ordem lexicográfica. Tamanhos: 1k–100k.
Atualização (2026-12-27): topo vira "arquivo único" interno (só total + amostra, sem download). Nova seção "Filtro BIP-39" embaixo: filtra frases com checksum BIP-39 válido (lista inglês, backend/bip39_english.txt), em arquivos de 1k–100k válidas, N arquivos por rodada, cursor "começar na frase nº" para continuar, modo enviar/colar .txt, download individual e .zip. Backend: combos.py (combinatória), bip39.py (jobs em background com ProcessPool, /api/bip39/*). Testado (iteration_1).
Atualização (2026-12-27): filtro 'Todos' (bip39_scan.c, scanner C em 64 chunks) gera ~30M válidas em milhares de arquivos; lista paginada + zip por intervalo; jobs persistidos em /tmp/bip39_jobs. Testado iteration_2.
