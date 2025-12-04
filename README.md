# Sistema de Votação de Condomínio

Backend em FastAPI que implementa os requisitos funcionais descritos em `requisitos.pdf` (votação 100% virtual, perfis, pesos, modos síncrono/assíncrono, fórum, voto aberto/secreto, histórico por unidade) e suporta arquitetura com fila (RabbitMQ) estilo producer/consumer.

## Como rodar

1) Crie o ambiente (já há `.venv` configurado). Caso precise: `python -m venv .venv`
2) Ative (PowerShell): `./.venv/Scripts/Activate.ps1`
3) Instale deps: `pip install -r requirements.txt`
4) Suba o servidor: `uvicorn app.main:app --reload`
5) (Opcional, para seguir o diagrama de mensageria) defina `RABBITMQ_URL` e rode o worker de consumo: `python worker.py`
6) (Frontend simples) abra `frontend/index.html` no navegador. O CORS já está liberado para `file://` e `http://localhost`. Ajuste `API_URL` em `frontend/app.js` se o backend não estiver em `http://localhost:8000`.

## Fluxo mínimo

1. `POST /admin/seed` cria admin padrão (`admin`/`admin123`).
2. Autentique: `POST /auth/login` → bearer token.
3. Cadastre titular: `POST /admin/titulares` com doc_id/tipo/senha.
4. Cadastre unidades: `POST /admin/lotes` e `POST /admin/casas` (casa referencia lotes; peso 2 fixo por regra).
5. (Opcional) Cadastre procurador: `POST /titulares/{id}/procuradores` (pelo admin ou pelo próprio titular).
6. Crie votação: `POST /admin/votacoes` (tipo síncrona/assíncrona, modo aberta/secreta, opções, janelas de tempo).
7. Abra votação: `POST /admin/votacoes/{id}/abrir` (garante apenas 1 síncrona ativa).
8. Vote: `POST /votacoes/{id}/votar` (titular; ou procurador informando `titular_contexto_id`). Peso calculado: lotes sem casa = 1; cada casa = 2 (mesmo com vários lotes). Último voto antes do fim prevalece. Se `RABBITMQ_URL` estiver configurado, o endpoint apenas enfileira a intenção e responde `{"queued": true}`; o worker persiste o voto.
9. Encerrar: `POST /admin/votacoes/{id}/encerrar` (detecta empate → status `empate`).
10. Resultado: `GET /votacoes/{id}/resultado` (apenas encerrada). Modo aberto retorna votos por unidade (lote ou casa).
11. Fórum assíncrono: `POST /votacoes/{id}/mensagens` (somente votações assíncronas ativas; suporta parent_id); `GET /votacoes/{id}/mensagens` traz árvore.

## Notas de regra implementadas

- Um voto por titular por votação; peso multiplicado pelas unidades do titular (lote=1, casa=2, casa independe da qtde de lotes).
- Se titular votar, procurador não pode votar de novo; mas qualquer um pode **alterar** o voto enquanto a votação está ativa (último voto vale) — atendendo “alteração de voto”.
- Voto aberto mostra por unidade; voto secreto só totais.
- Votações síncronas: bloqueio de mais de uma ativa simultânea.
- Empate marca status `empate` para reabrir nova rodada.
- Notificação: gera log em `notificacoes` quando votação assíncrona abre (pode ser trocado por e-mail/push).
- Mensageria: fila `fila_intencoes_voto` via RabbitMQ (pika). Producer = endpoint `/votar`; consumer = `worker.py`. Se não houver RabbitMQ, o processamento é inline (fallback).

## Próximos passos sugeridos

- Adicionar testes automatizados e fixtures de dados.
- Adicionar validação de janela em votações agendadas (job/cron para abrir/fechar automaticamente).
- Substituir stub de notificação por serviço real (e-mail/SMS/push) e QR/link shortener para votações síncronas.
- Endpoints de histórico por unidade para o titular (hoje resultado cobre agregados; pode-se detalhar por titular).
- Separar fisicamente os bancos de cadastro e apuração, apontando `DATABASE_URL` para cadastro e `DATABASE_APURACAO_URL` para apuração (hoje usam a mesma URL por simplicidade).
