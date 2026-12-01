# Notas do protocolo (Android TV Remote v2)

O protocolo não tem documentação oficial. O que está aqui veio de leitura de projetos abertos (principalmente o `androidtvremote2`) e de teste em uma TCL com Android TV 9.

## Transporte

- TLS nas portas 6467 (pareamento) e 6466 (controle). O cliente apresenta um certificado RSA autoassinado; é por ele que a TV reconhece um controle já pareado.
- Cada mensagem é um protobuf precedido do seu tamanho em varint.

## Pareamento (6467)

1. `pairing_request` (campo 10) com nome do serviço e do cliente.
2. `pairing_option` (20) e `pairing_configuration` (30) pedindo código hexadecimal de 6 símbolos.
3. A TV mostra o código. O cliente manda `pairing_secret` (40) com
   `SHA-256(módulo cliente, expoente cliente, módulo TV, expoente TV, últimos 2 bytes do código)`.
   O primeiro byte do código é igual ao primeiro byte desse hash, então um código errado é detectado antes de enviar.

Toda mensagem leva `protocol_version = 2` e `status = 200`.

## Controle (6466)

- A TV abre com `remote_configure` (1) dizendo o que suporta; o cliente responde com os recursos em comum e depois confirma `remote_set_active` (2).
- A TV manda `remote_ping_request` (8) a cada ~5 s e espera a resposta (9).
- Teclas: `remote_key_inject` (10) com o KeyEvent do Android e a direção (3 = toque).
- Abrir app: `remote_app_link_launch_request` (90) com um link. Nesta TV só links `https://` de apps instalados funcionam; `market://` e esquemas próprios derrubam a conexão.
- Estado que a TV envia sozinha: app em primeiro plano (20), ligada/em espera (40), volume (50).
- Um certificado desconhecido não gera erro de protocolo: a TV simplesmente corta a conexão.

## Busca por voz (não entrou)

- Com o recurso de voz negociado, mandar `KEYCODE_SEARCH` faz a TV responder `remote_voice_begin` (30) com um `session_id`. O cliente devolve o begin, manda áudio em `remote_voice_payload` (31) e fecha com `remote_voice_end` (32).
- A referência fala em PCM 16-bit mono 8 kHz. Nesta TV, a 8 kHz o Assistente recebe e não entende nada; a 16 kHz reconheceu "abrir o aplicativo YouTube" e abriu o app.
- Quando considera que a fala acabou, a TV manda um `remote_voice_payload` só com o `session_id`.
- O que travou: com áudio vindo do microfone do navegador o reconhecimento foi instável (acertou 1 em várias tentativas com o mesmo áudio), e não achei a causa. Tamanho dos blocos e fala começando cedo demais foram hipóteses testadas sem conclusão.
