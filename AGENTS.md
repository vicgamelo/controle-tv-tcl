# AGENTS.md

Guia para agentes de IA (e para quem está usando um) colocarem este projeto para funcionar e mexerem nele sem quebrar nada.

O projeto é um controle remoto para Android TV / Google TV que roda como um servidor local em Python e é usado pelo navegador. Não tem dependências: só a biblioteca padrão e o comando `openssl`.

## Colocar para rodar

1. Confira os pré-requisitos: `python3 --version` (testado no 3.12), `openssl version`, e computador e TV no mesmo Wi-Fi, com a TV ligada.
2. Suba o servidor a partir da raiz do repositório. Ele não termina sozinho, então rode em segundo plano:

   ```bash
   python3 -m controle_tv
   ```

3. Deu certo quando a saída mostra `Controle de <nome da TV> (<IP>) no ar:` seguido dos endereços. Abra `http://localhost:8765`.
4. Na primeira vez a página mostra "Parear com a TV". Ao clicar em Parear, **a TV exibe um código de 6 caracteres que só a pessoa na frente dela consegue ler**. Peça o código para ela ou peça que ela mesma digite na página. Não tente adivinhar: um código errado é recusado localmente e a sessão continua aberta para tentar de novo.
5. Confira em `http://localhost:8765/api/status`: `connected: true` e `needs_pairing: false`.

Para usar no celular, a pessoa abre o endereço "no celular" que o servidor imprime. No macOS o firewall pode perguntar se o Python pode aceitar conexões; quem responde é a pessoa.

## Cuidados antes de mandar comandos

Qualquer chamada à API age na TV de verdade, e pode ter alguém assistindo.

- Pergunte antes de testar teclas, abrir apps ou mexer no volume. Para um teste discreto, aumente e diminua o volume uma vez e compare o `volume` do `/api/status`.
- **Não teste o botão de ligar/desligar sem avisar.** Desligada, a TV sai do Wi-Fi e não dá para religar por aqui; alguém vai ter que levantar.
- O servidor escuta em todas as interfaces por padrão, para o celular alcançar. Em rede que não seja a de casa, use `--bind 127.0.0.1`.
- Texto enviado pela página pode ser senha. Não registre nem mostre o conteúdo; para depurar o teclado use `CONTROLE_TV_IME_DEBUG=1`, que registra só contadores e tamanhos.
- O certificado e a chave do pareamento ficam em `~/.controle-tv/` (ou em `CONTROLE_TV_HOME`). Nunca copie esses arquivos para o repositório.

## Quando não funciona

| Sintoma | O que verificar |
| --- | --- |
| `Nenhuma TV encontrada` | TV ligada e no mesmo Wi-Fi? Veja se ela se anuncia: `dns-sd -B _androidtvremote2._tcp local.` no macOS, `avahi-browse -rt _androidtvremote2._tcp` no Linux. Se a rede bloqueia mDNS, descubra o IP no roteador e use `--host IP`. |
| Achou a TV errada | O servidor lista as outras TVs na saída; escolha com `--host IP`. |
| `TV inacessível em <IP>` na página | A TV desligou ou trocou de IP. `nc -z <IP> 6466` confirma se a porta responde. Reinicie o servidor para redescobrir. |
| Pede pareamento de novo | A TV esqueceu o controle (reset, ou o certificado mudou). É só parear outra vez. Para forçar, apague `~/.controle-tv/tv-<IP>.json`. |
| `Address already in use` | Já tem um servidor na porta. Use `--port` ou encerre o outro. |
| Só aparecem 3 ou 4 apps | Está sem ADB; veja a seção abaixo. |
| App some da lista | Sem ADB, um app conhecido que a TV não abre é escondido. A lista de escondidos fica em `missing` no `tv-<IP>.json`. |

## Apps instalados (ADB)

O protocolo do controle não informa os apps. A lista real só vem com ADB:

1. `adb` instalado no computador (`adb version`).
2. Depuração por rede ligada na TV. Normalmente: Configurações → Preferências do dispositivo → Sobre → clicar várias vezes em "Compilação" para liberar as Opções do desenvolvedor, e nelas ligar a depuração.
3. Na primeira conexão **a TV mostra um pedido de autorização que a pessoa precisa aceitar com o controle**. O agente não tem como aceitar por ela.

O servidor tenta sozinho ao iniciar e o botão de atualizar da página tenta de novo. `adb devices` deve mostrar `<IP>:5555  device`; `unauthorized` significa que faltou aceitar na TV. Para desligar esse comportamento, `--no-adb`.

## Mexer no código

```
controle_tv/
  __main__.py   linha de comando e escolha da TV
  discovery.py  mDNS
  cert.py       certificado do cliente e TLS
  pairing.py    pareamento (porta 6467)
  remote.py     conexão de controle (porta 6466), teclas e estado
  protocol.py   protobuf mínimo e enquadramento
  adb.py        ADB opcional
  apps.py       lista de apps e como abrir cada um
  server.py     HTTP: página e API
  web/          página (HTML, CSS e JS puros, sem build)
tests/          unittest; fake_tv.py é uma TV de mentira com TLS
app/            app Android em Flutter, fala direto com a TV (lib/src espelha os módulos acima)
docs/protocolo.md  o que se sabe do protocolo
```

Rode os testes antes de entregar qualquer mudança. Eles não precisam de TV:

```bash
python3 -m unittest discover -s tests -t .
```

No app: `cd app && flutter test && flutter analyze`. Mudança de protocolo vale para os dois lados.

Regras do projeto:

- **Sem dependências.** Nada de `pip install`, nem em teste. Se precisar de algo fora da biblioteca padrão, pergunte antes.
- **Sem etapa de build no frontend.** A página é servida como está em `web/`; arquivos novos precisam entrar em `STATIC` no `server.py`.
- Interface, mensagens de erro e comentários em português.
- Toda mudança de comportamento vem com teste. Mudança de protocolo se testa contra a `FakeTV`, e depois numa TV de verdade com a pessoa avisada.
- O protocolo não é documentado. O que for descoberto numa TV real vai para `docs/protocolo.md`, dizendo em qual modelo foi visto.

Tarefas comuns:

- **Nova tecla:** adicione o KeyEvent em `KEYS` no `remote.py` e um botão com `data-key="nome"` no `web/index.html`. Use `data-repeat` se segurar deve repetir.
- **Novo app conhecido:** adicione o pacote em `KNOWN` no `apps.py`. Só preencha o link se ele for `https://` e tiver sido visto abrindo o app numa TV; nas TVs testadas, `market://` e esquemas próprios derrubam a conexão.
- **Novo endpoint:** rota em `route()` no `server.py`. Todo POST exige `Content-Type: application/json`; isso é o que impede outro site de disparar comandos pelo navegador, então não afrouxe.

## O que não dá para fazer

- Ligar a TV pela rede, a menos que ela tenha opção de manter o Wi-Fi em espera.
- Digitar maiúsculas, acentos ou símbolos sem um campo de texto aberto na TV: aí o texto vai tecla a tecla e o servidor recusa o que não dá para mandar assim.
- Garantir outros modelos: foi testado em uma TCL com Android TV 9, a partir de um macOS.
