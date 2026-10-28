# Clientes · Taller de bicicletas

Reemplazo del Excel `CLIENTE.xlsm`. Interfaz web local (Flask + HTML/CSS) y base de datos en Google Sheets.

## Probar ya (sin Google)
    pip install -r requirements.txt
    copy .env.example .env        (queda MODO=local)
    python app.py                 -> abre http://127.0.0.1:5000
Los datos se guardan en `clientes_local.json`.

## Conectar Google Sheets
1. console.cloud.google.com -> crear proyecto -> habilitar **Google Sheets API** y **Google Drive API**.
2. IAM y administración -> Cuentas de servicio -> crear una -> pestaña Claves -> Agregar clave -> JSON.
   Guarda el archivo como `credenciales.json` en esta carpeta (NO lo compartas ni lo subas a GitHub).
3. El dueño crea una hoja de cálculo en SU Drive y la **comparte con el correo de la cuenta de servicio**
   (aparece en el JSON como `client_email`) con permiso de Editor.
4. Copia el ID de la hoja (la parte larga de la URL entre `/d/` y `/edit`) y en `.env` pon:
       MODO=sheets
       GOOGLE_SHEET_ID=el_id
5. `python app.py`. La primera vez crea la hoja "Clientes" con los encabezados.
