#!/usr/bin/env python3
import os
import time
import logging
import feedparser
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)

BOT_TOKEN = os.environ.get("BOT_TOKEN")
GROUP_ID = "@RadarDeOfertas_1"
DESCONTO_MINIMO = 30
RSS_URLS = ["https://www.promobit.com.br/feed/"]
OFERTAS_ENVIADAS_FILE = "ofertas_enviadas.txt"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def carregar_ofertas_enviadas():
    if not os.path.exists(OFERTAS_ENVIADAS_FILE):
        return set()
    with open(OFERTAS_ENVIADAS_FILE, "r") as f:
        return set(line.strip() for line in f.readlines())

def salvar_oferta_enviada(oferta_id):
    with open(OFERTAS_ENVIADAS_FILE, "a") as f:
        f.write(oferta_id + "\n")

def extrair_desconto(texto):
    matches = re.findall(r'(\d+)%', texto)
    return max(int(m) for m in matches) if matches else 0

def buscar_ofertas_rss():
    ofertas = []
    for url in RSS_URLS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:20]:
                ofertas.append({
                    "id": entry.get("id", entry.link),
                    "titulo": entry.title,
                    "link": entry.link,
                    "desconto": extrair_desconto(entry.title),
                    "descricao": entry.get("summary", "")[:300],
                })
        except Exception as e:
            logger.error(f"Erro ao buscar RSS: {e}")
    return ofertas

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    with open("meu_chat_id.txt", "w") as f:
        f.write(str(chat_id))
    await update.message.reply_text(
        "🎯 *Radar de Ofertas Bot ativado!*\n\n"
        "✅ Seu chat ID foi registrado!\n\n"
        f"Vou te notificar ofertas com *{DESCONTO_MINIMO}%+ de desconto*.\n\n"
        "/verificar - Buscar ofertas agora\n"
        "/status - Ver status do bot",
        parse_mode="Markdown"
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ofertas_enviadas = carregar_ofertas_enviadas()
    await update.message.reply_text(
        f"🤖 *Status do Bot*\n\n"
        f"✅ Bot ativo\n"
        f"📢 Grupo: {GROUP_ID}\n"
        f"🏷️ Desconto mínimo: {DESCONTO_MINIMO}%\n"
        f"📦 Ofertas notificadas: {len(ofertas_enviadas)}",
        parse_mode="Markdown"
    )

async def checar_e_notificar(context: ContextTypes.DEFAULT_TYPE):
    try:
        with open("meu_chat_id.txt", "r") as f:
            chat_id = int(f.read().strip())
    except:
        logger.warning("Chat ID não encontrado. Use /start primeiro.")
        return

    ofertas_enviadas = carregar_ofertas_enviadas()
    ofertas = buscar_ofertas_rss()

    for oferta in ofertas:
        if oferta["id"] in ofertas_enviadas:
            continue
        if oferta["desconto"] < DESCONTO_MINIMO and oferta["desconto"] != 0:
            salvar_oferta_enviada(oferta["id"])
            continue

        desconto_txt = f"🏷️ *{oferta['desconto']}% OFF*\n" if oferta['desconto'] > 0 else ""
        mensagem = (
            f"🚨 *Nova Oferta!*\n\n{desconto_txt}"
            f"📦 {oferta['titulo']}\n\n"
            f"🔗 [Ver oferta]({oferta['link']})"
        )
        keyboard = [[
            InlineKeyboardButton("✅ Postar", callback_data=f"postar|{oferta['id']}|{oferta['titulo'][:50]}"),
            InlineKeyboardButton("❌ Ignorar", callback_data=f"ignorar|{oferta['id']}")
        ]]
        try:
            await context.bot.send_message(
                chat_id=chat_id, text=mensagem,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            salvar_oferta_enviada(oferta["id"])
            time.sleep(1)
        except Exception as e:
            logger.error(f"Erro: {e}")

async def verificar_manualmente(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Buscando ofertas...")
    await checar_e_notificar(context)

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split("|")
    if data[0] == "ignorar":
        await query.edit_message_text("❌ Oferta ignorada.")
    elif data[0] == "postar":
        titulo = data[2] if len(data) > 2 else "Oferta"
        context.user_data["aguardando_link"] = titulo
        await query.edit_message_text(
            f"✅ Me manda o *link de afiliado* para:\n\n📦 *{titulo}*",
            parse_mode="Markdown"
        )

async def receber_link_afiliado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "aguardando_link" not in context.user_data:
        return
    titulo = context.user_data.pop("aguardando_link")
    link = update.message.text.strip()
    if not link.startswith("http"):
        await update.message.reply_text("⚠️ Link inválido. Manda o link completo.")
        context.user_data["aguardando_link"] = titulo
        return
    mensagem_grupo = (
        f"🔥 *OFERTA DO DIA!*\n\n📦 {titulo}\n\n"
        f"🛒 [CLIQUE AQUI]({link})\n\n⚡ Corre que pode acabar!"
    )
    try:
        await context.bot.send_message(chat_id=GROUP_ID, text=mensagem_grupo, parse_mode="Markdown")
        await update.message.reply_text("✅ *Oferta postada no grupo!* 🎉", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Erro ao postar: {e}")

async def job_verificar_ofertas(context: ContextTypes.DEFAULT_TYPE):
    await checar_e_notificar(context)

def main():
    print("🚀 Iniciando Radar de Ofertas Bot...")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("verificar", verificar_manualmente))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receber_link_afiliado))
    app.job_queue.run_repeating(job_verificar_ofertas, interval=1800, first=60)
    print("✅ Bot rodando!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
