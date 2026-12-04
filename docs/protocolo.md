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

## Texto (teclado do celular)

Visto numa TCL com Android TV 9, no login da conta Google.

- Quando um campo de texto ganha foco, a TV manda `remote_ime_key_inject` (20) com o app (`counter` no campo 1) e o estado do campo (`counter_field` no campo 1 do `text_field_status`), e às vezes `remote_ime_show_request` (22) com o mesmo estado.
- Logo depois ela manda um `remote_ime_batch_edit` (21) com contadores 1/1. Esses não são os do campo: mandar texto com eles faz a TV ignorar. Valem os do 20/22.
- Para escrever, o cliente manda `remote_ime_batch_edit` (21) com os contadores e um `edit_info` (`insert = 1`, `start = end = tamanho`, `value = texto`). O texto vai inteiro, com maiúsculas, acentos e símbolos.
- A cada mudança a TV responde com um 22 de contador novo e o tamanho do conteúdo. Ao fechar o teclado manda um 20 só com o app, sem o campo.
