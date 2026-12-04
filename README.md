# controle-tv-tcl

Controle remoto para Android TV / Google TV pelo Wi-Fi, direto do navegador do computador ou do celular. Nasceu de um controle sem pilha.

![Tela do controle](docs/tela.jpg)

Só usa a biblioteca padrão do Python: o protocolo da TV (Android TV Remote v2) foi implementado à mão, sem `protobuf`, sem `cryptography`, sem `pip install`.

## Como usar

Precisa de Python 3 (testado no 3.12) e do comando `openssl` (vem no macOS e na maioria dos Linux). TV e computador no mesmo Wi-Fi.

```bash
python3 -m controle_tv
```

O programa acha a TV na rede e mostra dois endereços: um para abrir no computador e outro para abrir no celular. Na primeira vez a TV mostra um código de 6 caracteres; digitar na página faz o pareamento, que fica salvo em `~/.controle-tv/`.

| Opção | Para quê |
| --- | --- |
| `--host IP` | escolher a TV quando há mais de uma, ou quando a descoberta falha |
| `--port 8765` | porta da página |
| `--bind 127.0.0.1` | não expor a página para a rede (o padrão aceita qualquer aparelho do Wi-Fi) |
| `--no-adb` | não usar ADB para os apps |

## O que faz

- Setas, OK, voltar, início, menu, volume, mudo, canal, entrada, mídia e liga/desliga; segurar repete.
- Mostra volume, app em primeiro plano e se a TV está em espera, tudo reportado pela própria TV.
- Atalhos de teclado no computador e campo para digitar texto na TV.
- Botões dos apps instalados (veja abaixo).
- Funciona como app na tela inicial do celular ("Adicionar à tela de início").

## Apps instalados

O protocolo do controle não diz quais apps a TV tem. São dois caminhos:

- **Com ADB** (TV com depuração por rede ligada e `adb` instalado no computador): a lista é a real, a mesma da tela inicial da TV, e qualquer app abre. Na primeira conexão a TV pede para autorizar o computador.
- **Sem ADB**: aparecem os apps conhecidos que têm link de abertura (YouTube, Netflix, Prime Video, Disney+). Se a TV não abrir um deles, ele some da lista.

## Como funciona

```
navegador ──HTTP──> servidor local (Python) ──TLS + protobuf──> TV :6466
                                            └─ pareamento ────> TV :6467
```

- `discovery.py` acha a TV por mDNS (`_androidtvremote2._tcp`).
- `pairing.py` faz o pareamento: a prova de que você leu o código é um SHA-256 das chaves públicas dos dois lados mais o código.
- `remote.py` mantém a conexão de controle, responde aos pings e guarda o estado que a TV envia.
- `protocol.py` é um protobuf mínimo (umas 80 linhas) para os poucos campos usados.
- `server.py` serve a página (`web/`) e a API JSON.

Mais detalhes do protocolo em [docs/protocolo.md](docs/protocolo.md). Para colocar para rodar com a ajuda de um agente de IA, veja [AGENTS.md](AGENTS.md).

## Limitações

- **Ligar a TV**: desligada, ela sai do Wi-Fi, então o botão só desliga. Só funciona se a TV tiver opção de manter a rede em espera.
- **Texto**: com um campo de texto aberto na TV vai exatamente como digitado (senhas inclusive). Sem campo aberto, só letras minúsculas, números e pontuação simples, tecla a tecla.
- O protocolo não é documentado pelo Google e pode mudar. Testado em uma TCL com Android TV 9.

## Testes

```bash
python3 -m unittest discover -s tests -t .
```

Os testes sobem uma TV de mentira (TLS com certificado de cliente) para exercitar pareamento e conexão de ponta a ponta, sem precisar de uma TV de verdade.
