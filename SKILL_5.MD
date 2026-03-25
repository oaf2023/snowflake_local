

# **Sistema de Notificaciones y Alertas Multicanal**

## **1\. Metadatos del Skill**

* **Nombre del Skill:** MULTICHANNEL\_ALERTING\_SYSTEM  
* **Objetivo:** Informar de manera automatizada a los equipos técnicos y de negocio sobre el estado final del pipeline de cada país (Éxito o Falla) y reportar cualquier anomalía o cambio detectado en la data histórica (capturado en el SKILL\_3).  
* **Componentes Core:**  
  * **Módulo Webhook:** Integración mediante API REST para enviar mensajes a canales de mensajería instantánea como Slack, Microsoft Teams o Google Chat.  
  * **Módulo SMTP:** Envío de correos electrónicos formales con resúmenes ejecutivos.  
  * **Motor de Enrutamiento:** Lógica que decide qué tipo de alerta enviar (ej. un simple INFO va por Slack, pero un CRITICAL o cambio histórico va por Email y Slack con menciones).

## **2\. Reglas de Negocio Definidas**

1. **Niveles de Severidad:** \* SUCCESS: Pipeline completado sin novedades. Notificación silenciosa o resumen diario.  
   * WARNING: Pipeline completado pero con cambios en el histórico. Requiere validación de negocio.  
   * ERROR: Falla en extracción, conexión o ejecución de SPs. Requiere intervención técnica inmediata.  
2. **Distribución por País:** Cada país puede tener canales o destinatarios de correo diferentes (ej. el equipo de Chile solo recibe alertas de la data de CHI).  
3. **Concurrencia:** Para no retrasar el fin del proceso general, las notificaciones a los distintos servicios (APIs y SMTP) de cada país deben dispararse de forma asíncrona o en hilos paralelos.

---

## **3\. Script de Automatización (Implementación)**

El siguiente script en Python proporciona la estructura completa para emitir las alertas. Utiliza librerías estándar y simula las llamadas a APIs externas, cumpliendo con la regla de concurrencia requerida.

Python

"""

Nombre: skill\_5\_antigravity\_notificaciones.py

Fecha: 2026-02-26

Utilidad: Sistema de notificaciones multicanal (Email y Webhooks) para alertar sobre el estado del pipeline ELT y notificar cambios históricos en Snowflake.

Conexiones/API: 

    \- smtplib / email.mime (Estándar de Python para envío de correos).

    \- requests (Simulado, para consumo de APIs REST/Webhooks tipo Slack/Teams).

Descripción de uso: 

    El script recibe una lista con los resultados finales del procesamiento por país. Dependiendo de la severidad (SUCCESS, WARNING, ERROR), formatea un mensaje y lo envía a través de correos electrónicos y webhooks hacia las plataformas de mensajería del equipo.

Ejemplo de resultado:

    \[CHI\] Preparando alertas nivel WARNING...

    \[CHI\] \[WEBHOOK\] Alerta enviada a Slack: 'Alerta Antigravity \[CHI\] \- WARNING: Se detectaron cambios en histórico...'

    \[CHI\] \[EMAIL\] Correo enviado a data-team-chi@empresa.com.

    \[CHI\] Notificaciones completadas.

"""

import sys

import time

import logging

\# import requests  \# Necesario en producción: pip install requests

\# import smtplib

\# from email.mime.text import MIMEText

\# Banderas de control de versión

ES\_PYTHON\_MAYOR\_313 \= sys.version\_info \>= (3, 13)

if ES\_PYTHON\_MAYOR\_313:

    import concurrent.futures

\# Configuración del Logger

logging.basicConfig(

    level=logging.INFO,

    format\='%(asctime)s \- ANTIGRAVITY-SKILL5 \- %(levelname)s \- %(message)s',

    datefmt='%Y-%m-%d %H:%M:%S'

)

logger \= logging.getLogger(\_\_name\_\_)

def enviar\_alerta\_webhook(cod\_pais, severidad, mensaje, url\_webhook):

    """

    Conecta a una API REST (ej. Webhook de Slack o Teams) para enviar un mensaje rápido.

    """

    payload \= {

        "text": f"\*Alerta Antigravity \[{cod\_pais}\]\* \- {severidad}\\n{mensaje}"

    }

    

    \# SIMULACIÓN DE LLAMADA HTTP POST

    \# response \= requests.post(url\_webhook, json=payload)

    \# if response.status\_code \== 200: ...

    

    time.sleep(0.5) \# Simulamos latencia de red

    logger.info(f"\[{cod\_pais}\] \[WEBHOOK\] Mensaje '{severidad}' enviado exitosamente al canal del equipo.")

    return True

def enviar\_alerta\_email(cod\_pais, severidad, mensaje, destinatarios):

    """

    Conecta a un servidor SMTP para enviar un correo detallado al equipo responsable.

    """

    asunto \= f"\[ANTIGRAVITY {cod\_pais}\] Reporte de Pipeline \- Estado: {severidad}"

    cuerpo \= f"Estimado equipo,\\n\\nEl sistema Antigravity reporta el siguiente estado para {cod\_pais}:\\n\\n{mensaje}\\n\\nSaludos,\\nBot Antigravity."

    

    \# SIMULACIÓN DE ENVÍO SMTP

    \# msg \= MIMEText(cuerpo)

    \# msg\['Subject'\] \= asunto

    \# msg\['From'\] \= "bot-antigravity@empresa.com"

    \# msg\['To'\] \= ", ".join(destinatarios)

    \# with smtplib.SMTP('smtp.empresa.com', 587\) as server:

    \#     server.send\_message(msg)

    

    time.sleep(1) \# Simulamos latencia del servidor de correo

    logger.info(f"\[{cod\_pais}\] \[EMAIL\] Correo enviado a: {destinatarios}")

    return True

def procesar\_notificaciones\_pais(datos\_alerta):

    """

    Orquesta el envío multicanal para un país específico basado en el resultado de su pipeline.

    """

    cod\_pais \= datos\_alerta\['codigo'\]

    severidad \= datos\_alerta\['estado'\]

    mensaje \= datos\_alerta\['detalle'\]

    config\_canales \= datos\_alerta\['canales'\]

    

    logger.info(f"\[{cod\_pais}\] Procesando notificaciones de nivel {severidad}...")

    

    try:

        \# Se envían webhooks siempre

        if 'webhook\_url' in config\_canales:

            enviar\_alerta\_webhook(cod\_pais, severidad, mensaje, config\_canales\['webhook\_url'\])

            

        \# Los correos se envían si hay WARNING o ERROR, o si se fuerza un reporte de SUCCESS

        if severidad in \['WARNING', 'ERROR'\] and 'emails' in config\_canales:

            enviar\_alerta\_email(cod\_pais, severidad, mensaje, config\_canales\['emails'\])

            

        logger.info(f"\[{cod\_pais}\] Ciclo de notificaciones cerrado correctamente.\\n")

        

    except Exception as e:

        logger.error(f"\[{cod\_pais}\] Fallo al enviar notificaciones: {str(e)}")

def main():

    \# Simulación de los resultados recolectados de los SKILLS 1 al 4

    resultados\_pipeline \= \[

        {

            "codigo": "CHI",

            "estado": "WARNING",

            "detalle": "Proceso completado. Se detectaron 2 cambios en la tabla histórica FACTURAS.",

            "canales": {"webhook\_url": "https://hooks.slack.com/services/.../CHI", "emails": \["data-chi@empresa.com"\]}

        },

        {

            "codigo": "COL",

            "estado": "SUCCESS",

            "detalle": "Extracción, carga y Stored Procedures ejecutados en tiempo óptimo (1.5s).",

            "canales": {"webhook\_url": "https://hooks.slack.com/services/.../COL", "emails": \["data-col@empresa.com"\]}

        },

        {

            "codigo": "ECU",

            "estado": "ERROR",

            "detalle": "Fallo de conexión a SQL Server tras 3 reintentos en el esquema origen.",

            "canales": {"webhook\_url": "https://hooks.slack.com/services/.../ECU", "emails": \["soporte-bd@empresa.com", "data-ecu@empresa.com"\]}

        },

        {

            "codigo": "PER",

            "estado": "SUCCESS",

            "detalle": "Pipeline finalizado al 100% sin alteraciones históricas.",

            "canales": {"webhook\_url": "https://hooks.slack.com/services/.../PER", "emails": \["data-per@empresa.com"\]}

        }

    \]

    logger.info(f"Iniciando SKILL\_5.MD \- Sistema de Notificaciones. Python \>= 3.13: {ES\_PYTHON\_MAYOR\_313}")

    if ES\_PYTHON\_MAYOR\_313:

        logger.info("Disparando alertas en modo CONCURRENTE (Multi-hilo)...\\n")

        with concurrent.futures.ThreadPoolExecutor(max\_workers=4) as executor:

            executor.map(procesar\_notificaciones\_pais, resultados\_pipeline)

    else:

        logger.info("Disparando alertas en modo SECUENCIAL (Python \<= 3.13)...\\n")

        for alerta in resultados\_pipeline:

            procesar\_notificaciones\_pais(alerta)

            

    logger.info("=== TODAS LAS COMUNICACIONES HAN SIDO DESPACHADAS \===")

if \_\_name\_\_ \== "\_\_main\_\_":

    main()

