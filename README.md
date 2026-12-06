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

## App Android

Em `app/` tem a mesma coisa como app Flutter, que fala direto com a TV, sem precisar do computador ligado. Acha a TV na rede (ou aceita o IP), pareia com o código da tela e guarda o certificado no próprio celular. Os botões de volume do celular mexem no volume da TV.

### Gerar o APK

Precisa do [Flutter](https://docs.flutter.dev/get-started/install) e do Android SDK (o Android Studio instala os dois). Confira com `flutter doctor`.

```bash
cd app
flutter build apk --release
```

O APK sai em `app/build/app/outputs/flutter-apk/app-release.apk`. Se o Gradle reclamar que não acha o Java, aponte para o que vem com o Android Studio (no macOS):

```bash
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
```

### Instalar no celular

Pelo arquivo, sem cabo:

1. Mande o `app-release.apk` para o celular (Drive, WhatsApp, e-mail, cabo como pendrive).
2. Abra o arquivo no celular. Na primeira vez o Android pede para permitir instalar apps daquela origem (o app de arquivos ou o navegador); permita.
3. Se o Play Protect avisar que o app não é conhecido, toque em "Mais detalhes" → "Instalar mesmo assim". O APK é assinado com a chave de debug, não passou pela Play Store.

Pelo cabo, com `adb`:

1. No celular, libere as Opções do desenvolvedor (Configurações → Sobre o telefone → Informações do software → tocar 7 vezes em "Número de compilação") e ligue a "Depuração USB".
2. Plugue o cabo e aceite o aviso "Permitir depuração USB?".
3. `adb devices` deve listar o celular como `device`. Então:

```bash
adb install -r app/build/app/outputs/flutter-apk/app-release.apk
```

Em Samsung, se o celular não aparece no `adb devices` mesmo com a depuração ligada, o culpado costuma ser o Bloqueador automático (Configurações → Segurança e privacidade), que bloqueia comandos pelo cabo. Nesse caso instale pelo arquivo.

Instalar uma versão nova por cima mantém o pareamento, desde que o APK tenha sido gerado na mesma máquina (mesma chave de debug). Gerado em outra máquina, desinstale antes e pareie de novo.

### Primeiro uso

1. Celular e TV no mesmo Wi-Fi, TV ligada.
2. Abra o app: a TV aparece em "Na rede". Se não aparecer (alguns roteadores bloqueiam a descoberta), digite o IP da TV em "Pelo IP"; ele fica nas configurações de rede da TV.
3. Toque em Parear. A TV mostra um código de 6 caracteres; digite no app.
4. Pronto. Das próximas vezes o app já abre conectado. Para trocar de TV, use o botão de setas no topo.

Para digitar senha ou e-mail, selecione o campo na TV, aperte OK e use "Digitar na TV" no app: com o teclado da TV aberto o texto vai exatamente como digitado. A lista de apps é a dos apps conhecidos (YouTube, Prime Video, Netflix, Disney+), porque o app não usa ADB; os que a TV não abre somem da lista.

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

Os do app: `cd app && flutter test`.

Os testes sobem uma TV de mentira (TLS com certificado de cliente) para exercitar pareamento e conexão de ponta a ponta, sem precisar de uma TV de verdade.
