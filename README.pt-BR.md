# CWP Community Extensions

Ferramentas independentes para administradores do Control Web Panel. Os comandos usam cópias de dados locais e não alteram o painel. O projeto não tem vínculo oficial com o CWP.

## Segunda rodada de contribuições

[Análise das 30 propostas](PROPOSALS.md) · [Guia de operação](REVIEW.md) · [Exemplo fictício](examples/review.json)

Das 30 ideias, 19 seguem como propostas distintas, seis foram incorporadas a outras, três já têm cobertura documentada e duas viraram tarefas de revisão. O relatório local analisa horários, mudanças HTTP, recuperação, isolamento, consumo de rede e incidentes.

```sh
python3 cwp_review.py examples/review.json --html pt-BR > review-pt.html
```

Abra o arquivo gerado no navegador. Os alertas do exemplo são intencionais e o comando retorna 1. Os dados são fornecidos pelo operador. O programa não acessa o servidor.

## Teste rápido

Em Linux com Python 3.10 ou superior, execute na pasta do projeto, sem privilégios de administrador.

```sh
python3 -m unittest discover -s tests -v
python3 cwp_checks.py backup --expected examples/expected.json --api examples/backups.json
python3 cwp_checks.py vhosts --hostname server.example.org examples/hostname.conf
python3 cwp_checks.py dkim --api examples/email-auth.json --zone server.example.org --owner none --external-dns
python3 cwp_checks.py queue < examples/queue.jsonl
```

Os três primeiros diagnósticos retornam 1 de propósito. Nos exemplos, falta um banco no backup diário, o bloco HTTPS só declara IPv4 e a zona de DNS não tem conta associada. A fila contém duas mensagens e três destinatários. O comando `spam` usa uma cópia local da pasta Maildir com as subpastas new e cur.

| Código | Interpretação |
| --- | --- |
| 0 | Dados resumidos sem condição de revisão acionada |
| 1 | Há algo a conferir no resultado |
| 2 | Entrada inconclusiva, formato incompatível ou erro de uso |

## Cuidados com os resultados

- **Backup** — Compare os nomes exatos com uma lista independente da mesma conta e data. Para o CWP Backup Server use `--observed` com uma lista conferida do snapshot. A opção `--api` lê a cópia periódica do servidor na API v2. A validação gzip não substitui um teste de restauração.
- **Apache** — Use trechos simples de VirtualHost. Uma declaração genérica pode funcionar e ainda exigir revisão. O teste não estabelece conexões.
- **DKIM** — Confira separadamente o vínculo com a conta, o serviço de assinatura e o DNS autoritativo.
- **Postfix** — Os motivos são estimativas por destinatário. Verifique se o comando que produziu o arquivo terminou com sucesso.
- **Spam** — A contagem usa nomes e marcas do Maildir. Uma mensagem não lida pode aparecer em várias contagens. Não há envio de e-mail.

Mantenha os dados reais fora do repositório. Use apenas exemplos fictícios em relatos públicos. Consulte o [guia completo](README.md) e os [cenários de regressão](SCENARIOS.md).
