# Runbook — installazione, esercizio e manutenzione

## 1. Architettura di esercizio
```
browser ──HTTPS──> reverse proxy (Caddy/Nginx, certificato TLS)
                      └──HTTP──> app (uvicorn, 2 worker, porta 8000)
                                      └──> PostgreSQL 16 (volume persistente)
```
Un piccolo VPS (2 vCPU, 2 GB RAM) è ampiamente sufficiente. Argon2 usa 64 MiB per login: con 2 worker prevedere almeno 512 MB liberi per l'app.

## 2. Prima installazione (produzione)
1. Copiare il repository sul server; creare `.env` da `.env.example`:
   - `POSTGRES_PASSWORD`: password robusta;
   - `PASSWORD_PEPPER`: stringa casuale lunga (`python -c "import secrets;print(secrets.token_urlsafe(48))"`). **Non cambiarla mai più** e conservarla insieme ai backup;
   - `COOKIE_SECURE=true`, `PUBLIC_BASE_URL=https://<dominio>`;
   - `SEED_DEMO=0` (nessun dato di prova).
2. Rimuovere da `docker-compose.yml` la pubblicazione della porta 5432.
3. `docker compose up -d --build` — all'avvio l'app esegue `ensure-db` (crea lo schema solo se manca).
4. Creare il primo amministratore:
   ```bash
   docker compose exec app python -m app.cli create-admin --email presidente@pallegirate.it --first Mario --last Rossi
   ```
   Aprire il link stampato e scegliere la password. Altri amministratori si creano poi dall'interfaccia (Soci → Aggiungi amministratore).
5. Reverse proxy, esempio Caddy:
   ```
   prenotazioni.pallegirate.it {
       reverse_proxy localhost:8000
   }
   ```

## 3. Operazioni quotidiane (amministratori)
| Situazione | Dove |
|---|---|
| Nuovo socio al banchetto (ha pagato 10 €) | Amministrazione → Soci → Nuovo socio → copiare il link e mandarlo al socio |
| Socio che ha perso il link / la password | Soci → "Link attivazione" / "Link reset" (il vecchio link smette di funzionare) |
| Rinnovo nell'ultimo mese | Soci → "Rinnova" |
| Tessera già scaduta | Soci → "Nuova tessera" (nuovo numero) |
| Prenotazione per chi chiama o passa dal bar | Giornata → Nuova prenotazione → "Per conto di un socio" |
| Allenamenti, partite, tornei | Giornata → Nuova prenotazione → "Blocco attività interna" |
| Disdetta telefonica | Giornata → "Cancella" (nessuna penalità) |
| Il socio paga prima di giocare | Giornata → "Pagata" |
| Il socio non si presenta | Giornata → "No-show" (dopo l'orario di inizio) |
| Il socio salda un no-show / eccezione accettata | Penalità → "Saldata" / "Giustifica" |

## 4. Backup e ripristino
Backup giornaliero (cron alle 03:30), conservazione 30 giorni:
```bash
docker compose exec -T db pg_dump -U pallegirate -Fc pallegirate > /backup/pallegirate-$(date +%F).dump
find /backup -name 'pallegirate-*.dump' -mtime +30 -delete
```
Ripristino:
```bash
docker compose stop app
docker compose exec -T db pg_restore -U pallegirate -d pallegirate --clean --if-exists < /backup/pallegirate-AAAA-MM-GG.dump
docker compose start app
```
Conservare a parte `.env` (in particolare `PASSWORD_PEPPER`): senza pepper le password del backup non sono più verificabili. Provare un ripristino su una macchina di test almeno una volta a stagione.

## 5. Aggiornamento dell'applicazione
```bash
git pull
docker compose up -d --build app
```
Le modifiche allo schema vanno scritte come script SQL incrementali in `db/migrations/` (da creare alla prima occorrenza) ed eseguite prima del riavvio. **Non usare** `init-db`/`seed` in produzione: cancellano tutti i dati.

## 6. Modifica dei parametri
In `.env`: `BOOKING_WINDOW_DAYS` (14), `MAX_ACTIVE_BOOKINGS` (3), `EXPIRY_NOTICE_DAYS` (30), `RENEWAL_WINDOW_DAYS` (30), `MEMBERSHIP_FEE_CENTS` (1000), poi `docker compose up -d app`.
Tariffe e orari limite sono dati nel database:
```sql
UPDATE sports SET price_cents = 6500 WHERE code = 'calcio';   -- le prenotazioni esistenti mantengono il vecchio prezzo
```
Il vincolo `CHECK (last_start + durata <= 23:00)` impedisce configurazioni che sforano la chiusura.

## 7. Monitoraggio
- Salute: `GET /healthz` → `{"status":"ok"}` (verifica anche il DB). Collegarlo a un monitor esterno (es. ogni 5 minuti).
- Log: `docker compose logs -f app` — gli errori 5xx sono stampati con traceback.
- Controllo di integrità (deve restituire 0 righe):
  ```sql
  SELECT a.id, b.id FROM bookings a JOIN bookings b ON a.court_id = b.court_id AND a.id < b.id
   AND a.status <> 'cancellata' AND b.status <> 'cancellata'
   AND tsrange(a.starts_at, a.ends_at) && tsrange(b.starts_at, b.ends_at);
  ```
- Pulizia periodica (mensile): `DELETE FROM sessions WHERE expires_at < now();`
- Storico operazioni: `SELECT * FROM audit_log ORDER BY at DESC LIMIT 50;`

## 8. Problemi noti e risoluzione
| Sintomo | Causa / rimedio |
|---|---|
| Errori 500 "cached plan must not change result type" | Lo schema è stato ricreato (`init-db`/`seed`) con l'app accesa: riavviare l'app |
| Un socio non riesce a entrare | Verificare in Soci che l'account sia "Attivo"; altrimenti inviare un nuovo link |
| "Link già utilizzato" / "scaduto" | Generare un nuovo link dalla scheda del socio |
| Il socio dice che lo slot era libero ma ha ricevuto "appena prenotato" | Comportamento corretto: un'altra richiesta è arrivata prima (regola di concorrenza) |
| Admin ha perso la password e non ci sono altri admin | `docker compose exec app python -m app.cli create-admin …` con un'altra email, poi dall'interfaccia "Link reset" per il vecchio account |
| `extension "btree_gist" is not available` | Usare un PostgreSQL con i moduli contrib (l'immagine ufficiale li include) |

## 9. Sicurezza
- Sempre dietro HTTPS con `COOKIE_SECURE=true`.
- Porta 5432 non esposta su Internet.
- Aggiornare l'immagine di PostgreSQL e le dipendenze Python almeno ogni 6 mesi (`pip list --outdated`).
- Limitazione dei tentativi di login: da configurare sul reverse proxy (es. 10 richieste/minuto per IP su `/api/auth/login`).
- Gli account degli ex-amministratori vanno disattivati: `UPDATE users SET is_disabled = true WHERE email = '…';`
