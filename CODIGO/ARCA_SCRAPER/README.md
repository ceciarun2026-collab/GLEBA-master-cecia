# ARCAScraper

Automatiza la descarga de comprobantes recibidos desde AFIP/ARCA con Selenium, extrae el CSV generado, lo normaliza con `pandas` y lo carga en Azure Table Storage.

## Flujo

1. Abre AFIP y realiza login.
2. Ingresa a `Mis Comprobantes`.
3. Selecciona la empresa `FRIGORIFICO DE AVES SOYCHU SAICFIA`.
4. Filtra comprobantes recibidos por rango de fechas.
5. Descarga el ZIP, extrae el CSV y lo procesa.
6. Limpia y normaliza el CSV con `pandas`.
7. Reemplaza la columna `moneda` con el `RowKey` parametrizado desde `TABLE-ARCA-MONEY-CODES`.
8. Consulta Azure Table Storage por el rango de fechas y sube solo registros nuevos.

## Estructura

- `app/main.py`: orquesta el flujo completo.
- `app/auth.py`: login en AFIP.
- `app/comprobantes.py`: navegación y descarga de comprobantes.
- `app/files.py`: espera del ZIP y extracción del CSV.
- `app/data_pipeline.py`: lectura, limpieza y transformación del CSV con `pandas`.
- `app/table_storage.py`: consulta y carga a Azure Table Storage.
- `app/key_vault.py`: lectura de secretos desde Azure Key Vault.
- `app/config.py`: helpers de configuración y variables de entorno.
- `test/unit/`: pruebas unitarias y validaciones pequeñas.
- `test/integration/`: pruebas contra Azure o servicios externos.
- `test/manual/`: scripts manuales para inspección y diagnóstico.
- `test/output/`: archivos generados por pruebas o scripts manuales.
- `Dockerfile`: imagen para ejecutar en contenedor.

## Variables de entorno

### Requeridas

- `STORAGE-ACCOUNT-NAME`: nombre de la cuenta de Storage. El acceso usa `DefaultAzureCredential` y la identidad administrada del entorno.
- `TABLE-ARCA-INVOICES`: nombre de la tabla destino en Azure Table Storage.
- `TABLE-HEALTHCHECK-ERRORS`: nombre de la tabla para registrar errores de ejecución.
- `TABLE-ARCA-MONEY-CODES`: nombre de la tabla parametrizada con los códigos de moneda.

### Alternativas para credenciales ARCA

Para publicar el evento de finalizaciÃ³n en Service Bus configura `SERVICE-BUS-NAMESPACE` (por ejemplo `mi-namespace.servicebus.windows.net`) y `SERVICE-BUS-QUEUE`. El acceso usa `DefaultAzureCredential`; la identidad administrada o el usuario local debe tener el rol `Azure Service Bus Data Sender`.

Si `KEY-VAULT-URL` no está disponible o falla, el scraper puede usar:

- `CUIT`
- `AFIP_CLAVE`

### Opcionales

- `KEY-VAULT-URL`: URL del Azure Key Vault.
- `LOOKBACK-DAYS`: cantidad de días hacia atrás para consultar en ARCA y para buscar duplicados en Table Storage. Ejemplo: `10`.
- `HEADLESS`: `true` o `false` para controlar el modo de Chrome en la ejecución principal. El valor predeterminado es `true`.

## Prueba de integraciÃ³n de Service Bus

Ejecuta `python -m test.integration.test_service_bus` para publicar un mensaje real y comprobar la respuesta del publicador. La prueba utiliza `uploaded_count=0` y muestra el `run_id` enviado para poder localizar el mensaje en la cola.

## Secretos esperados en Key Vault

El scraper busca estos secretos:

- `ARCA-CUIT`
- `ARCA-PASSWORD`

## Monedas parametrizadas

La columna `moneda` del CSV se transforma usando la tabla `TABLE-ARCA-MONEY-CODES`.

La tabla debe contener:

- `PartitionKey = ARCA_MONEY_CODE`
- `RowKey = código canónico que quedará almacenado`
- `codigo_arca = valor que llega desde ARCA/AFIP`

Ejemplo:

- `codigo_arca = $` -> `RowKey = ARS`
- `codigo_arca = &euro;` -> `RowKey = EUR`
- `codigo_arca = USD` -> `RowKey = USD`

Esto permite parametrizar monedas nuevas sin cambiar el código.

## Ejecución local

Desde la raíz del proyecto:

```bash
pip install -r requirements.txt
python -m app.main
```

Actualmente `app/main.py` ejecuta usando la variable `HEADLESS`:

```python
run_scraper(headless=env_bool("HEADLESS", default=True))
```

En contenedores debe mantenerse `HEADLESS=true`, porque no existe una interfaz gráfica. Para una ejecución local visual puedes usar `HEADLESS=false`.

## Pruebas manuales

Para inspeccionar la lectura del CSV y las filas ajustadas:

```bash
python -m test.manual.csv_reading
```

Los archivos generados por scripts manuales deben quedar en `test/output/`.

## Pruebas de integración

Para probar la carga completa a Table Storage con un CSV local:

```bash
python -m test.integration.test_table_storage
```

Para probar Key Vault:

```bash
python -m test.integration.test_key_vault
```

## Ejecución con Docker

Construcción:

```bash
docker build -t scraper-arca:latest .
```

Ejecución:

```bash
docker run --rm --env-file .env scraper-arca:latest
```

## Azure Container Apps

Para Azure Container Apps, el archivo importante es el `Dockerfile`. El flujo general es:

1. Construir la imagen.
2. Subirla a un registry, por ejemplo Azure Container Registry.
3. Configurar en Azure las variables de entorno necesarias.
4. Asignar identidad administrada si vas a leer secretos desde Key Vault con `DefaultAzureCredential`.

## Notas de implementación

- El CSV se lee con `pandas`, pero antes se sanitiza como texto para corregir casos concretos como `&euro;`.
- Las columnas se normalizan antes de enviarse a Table Storage, removiendo acentos y caracteres especiales.
- `PartitionKey` se construye desde `Fecha de Emision` en formato `yyyymmdd`.
- `RowKey` se construye a partir de `Nro. Doc. Emisor`, `Punto de Venta` y `Numero Desde`.
- Cada entidad nueva se crea con `status = "PENDIENTE_SAP"`.
- Antes de subir, se consultan las entidades existentes en Table Storage para el rango definido por `LOOKBACK-DAYS`.
- Solo se suben entidades nuevas según la combinación `PartitionKey` + `RowKey`.
- La tabla se crea automáticamente si no existe.
- Si una fila del CSV viene mal formada, el proceso la corrige cuando es posible o la registra para revisión.
- El progreso de subida se registra en logs al `25%`, `50%`, `75%` y `100%`.

## Observaciones

- El proyecto usa `webdriver-manager`, por lo que el runtime necesita poder resolver y descargar el driver correspondiente.
- Si vas a ejecutar en Azure con Key Vault, verifica permisos de la identidad sobre secretos.
- El README describe el flujo actual del código. `README_DEPLOY.md` contiene el paso a paso de despliegue.
