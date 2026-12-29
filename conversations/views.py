# import tempfile
# import re

# from rest_framework.views import APIView
# from rest_framework.response import Response
# from rest_framework.permissions import AllowAny
# from rest_framework.decorators import api_view

# from django.shortcuts import render

# from agents.models import VoiceAgent
# from assistant.management.commands.stt import speech_to_text
# from conversations.services.core.dialogue_engine import process_message
# from conversations.services.speech_service import synthesize_to_base64
# from conversations.services.translator_service import detect_language, translate_text
# from .models import Conversation, Message
# from .serializers import ConversationSerializer, MessageSerializer


# # ======================================================
# # DEMO PAGE
# # ======================================================

# def demo_page(request):
#     return render(request, "demo_chat.html")


# # ======================================================
# # AUTHENTICATED AGENT CHAT
# # ======================================================

# class ChatAPIView(APIView):
#     authentication_classes = []
#     permission_classes = []

#     def post(self, request, agent_id):
#         api_key = request.headers.get("X-API-KEY")

#         agent = VoiceAgent.objects.filter(
#             id=agent_id,
#             api_key=api_key,
#             is_active=True
#         ).first()

#         if not agent:
#             return Response({"error": "Unauthorized"}, status=401)

#         message = request.data.get("message")
#         if not message:
#             return Response({"error": "Message required"}, status=400)

#         session_id = request.data.get("session_id")

#         reply, session_id = process_message(
#             agent=agent,
#             message=message,
#             session_id=session_id
#         )

#         return Response({
#             "agent": agent.name,
#             "reply": reply,
#             "session_id": session_id
#         })


# # ======================================================
# # TTS HELPER
# # ======================================================

# def clean_for_tts(text: str) -> str:
#     if not text:
#         return ""

#     # Remove emojis
#     text = re.sub(r"[\U00010000-\U0010ffff]", "", text)

#     # Remove markdown **bold**
#     text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)

#     # Remove remaining markdown symbols
#     text = re.sub(r"[*_`~>#]", "", text)

#     # Normalize spaces
#     text = re.sub(r"\s+", " ", text).strip()

#     return text


# # ======================================================
# # DEMO CHAT — Insurance Bot (Auto-Activated)
# # ======================================================

# class DemoChatAPIView(APIView):
#     permission_classes = [AllowAny]
#     authentication_classes = []

#     def post(self, request):
#         session_id = request.data.get("session_id")
#         language = "en"

#         industry_id = request.data.get("industry_id")
#         role_id = request.data.get("role_id")

#         print("Industry ID:", industry_id)
#         print("Role ID:", role_id)

#         bot = None

#         # ✅ Priority 1: Find by role_id
#         if role_id:
#             bot = VoiceAgent.objects.filter(
#                 role_template_id=role_id,
#                 is_demo=True,
#                 is_active=True
#             ).first()

#         # ✅ Priority 2: Find by industry_id
#         if not bot and industry_id:
#             bot = VoiceAgent.objects.filter(
#                 role_template__industry_id=industry_id,
#                 is_demo=True,
#                 is_active=True
#             ).first()

#         # ✅ Final fallback
#         if not bot:
#             bot = VoiceAgent.objects.filter(
#                 is_demo=True,
#                 is_active=True
#             ).first()

#         if not bot:
#             return Response({"error": "No demo bot found"}, status=404)

#         print("SELECTED BOT:", bot.role_template.role_name)

#         if not bot:
#             return Response({"error": "No Insurance Advisor bot found. Please configure one in admin."}, status=404)

#         audio_file = request.FILES.get("audio")
#         message = request.data.get("message")

#         # 🎧 AUDIO → STT
#         if audio_file:
#             with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as f:
#                 for chunk in audio_file.chunks():
#                     f.write(chunk)
#                 audio_path = f.name

#             message = speech_to_text(audio_path)

#             if not message:
#                 fallback = "Sorry, I could not hear you clearly. Please try again."
#                 return Response({
#                     "reply": fallback,
#                     "audio": synthesize_to_base64(fallback, language=language, mode="web"),
#                     "session_id": session_id
#                 })

#         # 🟢 GREETING
#         if not session_id and not message:
#             message = "start conversation"

#         if not message:
#             return Response({"error": "message or audio required"}, status=400)

#         # Auto detect language from user message
#         if message and message != "start conversation":
#             language = detect_language(message)
#         else:
#             language = "en"

#         # Translate user message → English for AI
#         message_for_ai = message
#         if language != "en":
#             message_for_ai = translate_text(message, from_lang=language, to_lang="en")
#         reply, session_id = process_message(
#             agent=bot,
#             message=message_for_ai,
#             session_id=session_id
#         )

#         # Translate AI reply → user's language
#         reply_for_user = reply
#         if language != "en":
#             reply_for_user = translate_text(reply, from_lang="en", to_lang=language)

#         clean_reply = clean_for_tts(reply_for_user)

#         return Response({
#             "user_text": message,
#             "reply": reply_for_user,
#             "audio": synthesize_to_base64(clean_reply, language=language, mode="web"),
#             "session_id": session_id
#         })


# # ======================================================
# # CONVERSATION HISTORY APIs
# # ======================================================

# # Get all conversations (for dashboard)
# @api_view(["GET"])
# def get_conversations(request):
#     conversations = Conversation.objects.all().order_by("-started_at")
#     serializer = ConversationSerializer(conversations, many=True)
#     return Response({
#         "count": conversations.count(),
#         "data": serializer.data
#     })


# # Get full conversation (messages)
# @api_view(["GET"])
# def get_conversation_messages(request, session_id):
#     try:
#         conversation = Conversation.objects.get(session_id=session_id)
#     except Conversation.DoesNotExist:
#         return Response({"error": "Conversation not found"}, status=404)

#     messages = Message.objects.filter(conversation=conversation).order_by("created_at")
#     serializer = MessageSerializer(messages, many=True)

#     return Response({
#         "session_id": conversation.session_id,
#         "user_number": conversation.user_number,
#         "messages": serializer.data
#     })




# # ======================================================
# # CALL ANALYTICS DASHBOARD
# # ======================================================

# from django.db.models import Count, Avg, F, ExpressionWrapper, DurationField, Q
# from django.http import JsonResponse
# from collections import OrderedDict

# def call_analytics_page(request):
#     return render(request, "call_analytics.html")


# @api_view(["GET"])
# def call_analytics_data(request):
#     """
#     Returns all voice-call conversations grouped by user_number,
#     with summary stats for the dashboard.
#     """
#     conversations = Conversation.objects.all().order_by("-started_at")

#     total_sessions = conversations.count()

#     total_messages = Message.objects.filter(
#         conversation__in=conversations
#     ).count()

#     # Average duration (only completed calls)
#     completed = conversations.filter(ended_at__isnull=False)
#     avg_dur = None
#     if completed.exists():
#         durations = []
#         for c in completed:
#             delta = (c.ended_at - c.started_at).total_seconds()
#             if delta > 0:
#                 durations.append(delta)
#         avg_dur = round(sum(durations) / len(durations)) if durations else 0

#     # Group by user_number
#     number_map = OrderedDict()
#     for c in conversations:
#         num = c.user_number or "unknown"
#         if num not in number_map:
#             number_map[num] = {
#                 "user_number": num,
#                 "session_count": 0,
#                 "last_call": None,
#                 "sessions": [],
#             }

#         msg_count = c.messages.count()
#         duration = None
#         if c.ended_at and c.started_at:
#             duration = round((c.ended_at - c.started_at).total_seconds())

#         number_map[num]["session_count"] += 1

#         if number_map[num]["last_call"] is None:
#             number_map[num]["last_call"] = c.started_at.isoformat()

#         number_map[num]["sessions"].append({
#             "session_id": c.session_id,
#             "started_at": c.started_at.isoformat(),
#             "ended_at": c.ended_at.isoformat() if c.ended_at else None,
#             "message_count": msg_count,
#             "duration_seconds": duration,
#         })

#     return Response({
#         "total_sessions": total_sessions,

#         "total_messages": total_messages,
#         "avg_duration_seconds": avg_dur or 0,
#         "numbers": list(number_map.values()),
#     })


# @api_view(["GET"])
# def call_analytics_session(request, session_id):
#     """
#     Returns full message list for a specific session.
#     """
#     try:
#         conversation = Conversation.objects.get(session_id=session_id)
#     except Conversation.DoesNotExist:
#         return Response({"error": "Session not found"}, status=404)

#     messages = Message.objects.filter(conversation=conversation).order_by("created_at")

#     duration = None
#     if conversation.ended_at and conversation.started_at:
#         duration = round((conversation.ended_at - conversation.started_at).total_seconds())

#     return Response({
#         "session_id": conversation.session_id,
#         "user_number": conversation.user_number,
#         "started_at": conversation.started_at.isoformat(),
#         "ended_at": conversation.ended_at.isoformat() if conversation.ended_at else None,
#         "duration_seconds": duration,
#         "messages": [
#             {
#                 "role": m.role,
#                 "text": m.text,
#                 "created_at": m.created_at.isoformat(),
#             }
#             for m in messages
#         ],
#     })


# # ======================================================
# # PER-BOT ANALYTICS (additive — existing APIs untouched)
# # ======================================================

# @api_view(["GET"])
# def call_analytics_per_bot(request):
#     """
#     Returns analytics broken down by each bot (VoiceAgent).
#     Computes per-bot: sessions, durations, messages, activity timeline.
#     """
#     from agents.models import VoiceAgent

#     bots = VoiceAgent.objects.filter(is_active=True)
#     bot_stats = []

#     for bot in bots:
#         convos = Conversation.objects.filter(agent=bot)
#         total_sessions = convos.count()

#         if total_sessions == 0:
#             continue


#         total_messages = Message.objects.filter(conversation__agent=bot).count()

#         # Duration stats (only completed calls)
#         completed = convos.filter(ended_at__isnull=False)
#         durations = []
#         for c in completed:
#             delta = (c.ended_at - c.started_at).total_seconds()
#             if delta > 0:
#                 durations.append(delta)

#         avg_dur = round(sum(durations) / len(durations)) if durations else 0
#         total_dur = round(sum(durations)) if durations else 0
#         min_dur = round(min(durations)) if durations else 0
#         max_dur = round(max(durations)) if durations else 0

#         # Messages per session
#         avg_msgs = round(total_messages / total_sessions, 1) if total_sessions else 0

#         # Activity timeline
#         first_convo = convos.order_by("started_at").first()
#         last_convo = convos.order_by("-started_at").first()

#         bot_stats.append({
#             "bot_id": str(bot.id),
#             "bot_name": bot.name,
#             "industry": bot.industry.name if bot.industry else "—",
#             "company": bot.company_name or "—",
#             "total_sessions": total_sessions,

#             "total_messages": total_messages,
#             "avg_duration_seconds": avg_dur,
#             "total_duration_seconds": total_dur,
#             "min_duration_seconds": min_dur,
#             "max_duration_seconds": max_dur,
#             "avg_messages_per_session": avg_msgs,
#             "first_call": first_convo.started_at.isoformat() if first_convo else None,
#             "last_call": last_convo.started_at.isoformat() if last_convo else None,
#         })

#     # Sort by total sessions descending
#     bot_stats.sort(key=lambda x: x["total_sessions"], reverse=True)

#     return Response({"bots": bot_stats})


# # ======================================================
# # LEAD ANALYSIS DASHBOARD + API
# # ======================================================

# from .models import LeadAnalysis
# from .serializers import LeadAnalysisSerializer


# def lead_analysis_page(request):
#     return render(request, "lead_analysis.html")


# @api_view(["GET"])
# def lead_analysis_data(request):
#     """
#     Returns all lead analyses with summary stats.
#     Query params:
#         ?level=hot|warm|cold|not_interested  — filter by lead level
#         ?agent=<agent_id>                     — filter by bot/agent
#     """
#     leads = LeadAnalysis.objects.select_related(
#         "conversation", "agent"
#     ).order_by("-analyzed_at")

#     # Filters
#     level = request.GET.get("level")
#     if level:
#         leads = leads.filter(lead_level=level)

#     agent_id = request.GET.get("agent")
#     if agent_id:
#         leads = leads.filter(agent_id=agent_id)

#     # Stats
#     total = leads.count()
#     hot = leads.filter(lead_level="hot").count()
#     warm = leads.filter(lead_level="warm").count()
#     cold = leads.filter(lead_level="cold").count()
#     not_interested = leads.filter(lead_level="not_interested").count()

#     serializer = LeadAnalysisSerializer(leads, many=True)

#     return Response({
#         "total": total,
#         "stats": {
#             "hot": hot,
#             "warm": warm,
#             "cold": cold,
#             "not_interested": not_interested,
#         },
#         "leads": serializer.data,
#     })


# @api_view(["GET"])
# def lead_analysis_detail(request, session_id):
#     """
#     Returns lead analysis for a specific session, including full conversation.
#     """
#     try:
#         conversation = Conversation.objects.get(session_id=session_id)
#     except Conversation.DoesNotExist:
#         return Response({"error": "Conversation not found"}, status=404)

#     try:
#         lead = LeadAnalysis.objects.select_related(
#             "conversation", "agent"
#         ).get(conversation=conversation)
#     except LeadAnalysis.DoesNotExist:
#         return Response({"error": "Lead analysis not available for this session"}, status=404)

#     messages = Message.objects.filter(conversation=conversation).order_by("created_at")

#     return Response({
#         "lead": LeadAnalysisSerializer(lead).data,
#         "messages": [
#             {
#                 "role": m.role,
#                 "text": m.text,
#                 "created_at": m.created_at.isoformat(),
#             }
#             for m in messages
#         ],
#     })


# # ======================================================
# # TELECOM CDR WEBHOOK (POST — receives call data after call ends)
# # ======================================================

# from .models import CallDetailRecord
# from datetime import datetime as dt


# @api_view(["POST"])
# def telecom_cdr_webhook(request):
#     """
#     Receives Call Detail Record from telecom system after each call ends.
#     Matches recording_file_name (minus .wav) to Conversation.session_id.
#     No authentication required (as per telecom team agreement).
#     """
#     data = request.data

#     # Validate required fields
#     required = ["call_id", "phone_number", "calldate", "did", "uniqueid"]
#     missing = [f for f in required if f not in data]
#     if missing:
#         return Response(
#             {"error": f"Missing required fields: {', '.join(missing)}"},
#             status=400
#         )

#     # Check for duplicate (by uniqueid)
#     if CallDetailRecord.objects.filter(uniqueid=data["uniqueid"]).exists():
#         return Response(
#             {"status": "duplicate", "message": "CDR already received for this uniqueid"},
#             status=200
#         )

#     # Parse dates safely
#     try:
#         calldate = dt.strptime(data["calldate"], "%Y-%m-%d %H:%M:%S")
#     except (ValueError, TypeError):
#         calldate = None

#     answer_time = None
#     if data.get("answer_time"):
#         try:
#             answer_time = dt.strptime(data["answer_time"], "%Y-%m-%d %H:%M:%S")
#         except (ValueError, TypeError):
#             pass

#     # Extract session_id from recording_file_name (strip .wav extension)
#     recording_file = data.get("recording_file_name", "")
#     session_id = recording_file.replace(".wav", "").strip() if recording_file else ""
    
#     print(f"🔍 DEBUG: Attempting to match CDR. Telecom Filename: '{recording_file}' -> Extracted ID: '{session_id}'")

#     # Try to match to existing Conversation
#     conversation = None
#     matched = False
#     if session_id:
#         try:
#             conversation = Conversation.objects.get(session_id=session_id)
#             matched = True
#             print(f"✅ MATCH FOUND! Conversation ID: {conversation.id}")
#         except Conversation.DoesNotExist:
#             print(f"❌ NO MATCH: Could not find any Conversation with session_id='{session_id}'")
    
#     raw_phone = data.get("phone_number", "")
#     if raw_phone:
#         # Extract last 10 digits to handle +91, 0, etc.
#         clean_phone = "".join(filter(str.isdigit, raw_phone))[-10:]
        
#         if clean_phone:
#             # Find the most recent conversation for this phone number
#             conversation = Conversation.objects.filter(
#                 user_number__icontains=clean_phone
#             ).order_by("-started_at").first()

#     if conversation:
#         matched = True
#         print(f"✅ SUCCESS: CDR Matched to Lead! Phone: {raw_phone} -> Conv ID: {conversation.id}")
#     else:
#         print(f"⚠️ UNMATCHED: CDR saved but no matching Lead found for Phone: {raw_phone}")

#     # Save CDR
#     cdr = CallDetailRecord.objects.create(
#         conversation=conversation,
#         telecom_call_id=data.get("call_id", 0),
#         phone_number=raw_phone,
#         calldate=calldate,
#         did=data.get("did", ""),
#         duration=data.get("duration", 0),
#         disposition=data.get("disposition", "ANSWERED"),
#         call_type=data.get("call_type", "OUTBOUND"),
#         answer_time=answer_time,
#         uniqueid=data["uniqueid"],
#         recording_file_name=data.get("recording_file_name", ""),
#         matched=matched,
#     )

#     result = {
#         "status": "success",
#         "cdr_id": cdr.id,
#         "matched": matched,
#     }

#     if matched:
#         result["conversation_id"] = conversation.id
#         result["agent_name"] = conversation.agent.name if conversation.agent else None
#         print(f"📞 CDR RECEIVED & MATCHED: {data['phone_number']} → session {session_id[:12]}...")
#     else:
#         print(f"📞 CDR RECEIVED (unmatched): {data['phone_number']} — recording: {recording_file}")

#     return Response(result, status=201)


# @api_view(["GET"])
# def telecom_cdr_list(request):
#     """
#     Returns all CDR records with optional filters.
#     Query params: ?matched=true|false  &did=+91...  &disposition=ANSWERED
#     """
#     cdrs = CallDetailRecord.objects.select_related("conversation", "conversation__agent").order_by("-received_at")

#     # Filters
#     matched = request.GET.get("matched")
#     if matched is not None:
#         cdrs = cdrs.filter(matched=matched.lower() == "true")

#     did = request.GET.get("did")
#     if did:
#         cdrs = cdrs.filter(did=did)

#     disposition = request.GET.get("disposition")
#     if disposition:
#         cdrs = cdrs.filter(disposition=disposition)

#     total = cdrs.count()
#     matched_count = cdrs.filter(matched=True).count()
#     unmatched_count = cdrs.filter(matched=False).count()

#     records = []
#     for cdr in cdrs[:200]:  # Limit to 200 records
#         record = {
#             "id": cdr.id,
#             "telecom_call_id": cdr.telecom_call_id,
#             "phone_number": cdr.phone_number,
#             "calldate": cdr.calldate.isoformat() if cdr.calldate else None,
#             "did": cdr.did,
#             "duration": cdr.duration,
#             "disposition": cdr.disposition,
#             "call_type": cdr.call_type,
#             "answer_time": cdr.answer_time.isoformat() if cdr.answer_time else None,
#             "uniqueid": cdr.uniqueid,
#             "recording_file_name": cdr.recording_file_name,
#             "matched": cdr.matched,
#             "received_at": cdr.received_at.isoformat(),
#         }
#         if cdr.matched and cdr.conversation:
#             record["session_id"] = cdr.conversation.session_id
#             record["agent_name"] = cdr.conversation.agent.name if cdr.conversation.agent else None
#         records.append(record)

#     return Response({
#         "total": total,
#         "matched": matched_count,
#         "unmatched": unmatched_count,
#         "records": records,
#     })















from bot.services.azure_storage import AzureBlobService
import tempfile
import re

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.decorators import api_view, permission_classes

from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone

from agents.models import VoiceAgent
from assistant.management.commands.stt import speech_to_text
from conversations.services.core.dialogue_engine import process_message
from conversations.services.speech_service import synthesize_to_base64
from conversations.services.translator_service import detect_language, translate_text
from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer


# ======================================================
# DEMO PAGE
# ======================================================

def demo_page(request):
    return render(request, "demo_chat.html")


# ======================================================
# AUTHENTICATED AGENT CHAT
# ======================================================

class ChatAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request, agent_id):
        api_key = request.headers.get("X-API-KEY")

        agent = VoiceAgent.objects.filter(
            id=agent_id,
            api_key=api_key,
            is_active=True
        ).first()

        if not agent:
            return Response({"error": "Unauthorized"}, status=401)

        message = request.data.get("message")
        if not message:
            return Response({"error": "Message required"}, status=400)

        session_id = request.data.get("session_id")

        reply, session_id = process_message(
            agent=agent,
            message=message,
            session_id=session_id
        )

        return Response({
            "agent": agent.name,
            "reply": reply,
            "session_id": session_id
        })


# ======================================================
# TTS HELPER
# ======================================================

def clean_for_tts(text: str) -> str:
    if not text:
        return ""

    # Remove emojis
    text = re.sub(r"[\U00010000-\U0010ffff]", "", text)

    # Remove markdown **bold**
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)

    # Remove remaining markdown symbols
    text = re.sub(r"[*_`~>#]", "", text)

    # Normalize spaces
    text = re.sub(r"\s+", " ", text).strip()

    return text


# ======================================================
# DEMO CHAT — Insurance Bot (Auto-Activated)
# ======================================================

class DemoChatAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        session_id = request.data.get("session_id")
        language = "en"

        industry_id = request.data.get("industry_id")
        role_id = request.data.get("role_id")

        print("Industry ID:", industry_id)
        print("Role ID:", role_id)

        bot = None

        # ✅ Priority 1: Find by role_id
        if role_id:
            bot = VoiceAgent.objects.filter(
                role_template_id=role_id,
                is_demo=True,
                is_active=True
            ).first()

        # ✅ Priority 2: Find by industry_id
        if not bot and industry_id:
            bot = VoiceAgent.objects.filter(
                role_template__industry_id=industry_id,
                is_demo=True,
                is_active=True
            ).first()

        # ✅ Final fallback
        if not bot:
            bot = VoiceAgent.objects.filter(
                is_demo=True,
                is_active=True
            ).first()

        if not bot:
            return Response({"error": "No demo bot found"}, status=404)

        print("SELECTED BOT:", bot.role_template.role_name)

        if not bot:
            return Response({"error": "No Insurance Advisor bot found. Please configure one in admin."}, status=404)

        audio_file = request.FILES.get("audio")
        message = request.data.get("message")

        # 🎧 AUDIO → STT
        if audio_file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as f:
                for chunk in audio_file.chunks():
                    f.write(chunk)
                audio_path = f.name

            message = speech_to_text(audio_path)

            if not message:
                fallback = "Sorry, I could not hear you clearly. Please try again."
                return Response({
                    "reply": fallback,
                    "audio": synthesize_to_base64(fallback, language=language, mode="web"),
                    "session_id": session_id
                })

        # 🟢 GREETING
        if not session_id and not message:
            message = "start conversation"

        if not message:
            return Response({"error": "message or audio required"}, status=400)

        # Auto detect language from user message
        if message and message != "start conversation":
            language = detect_language(message)
        else:
            language = "en"

        # Translate user message → English for AI
        message_for_ai = message
        if language != "en":
            message_for_ai = translate_text(message, from_lang=language, to_lang="en")
        reply, session_id = process_message(
            agent=bot,
            message=message_for_ai,
            session_id=session_id
        )

        # Translate AI reply → user's language
        reply_for_user = reply
        if language != "en":
            reply_for_user = translate_text(reply, from_lang="en", to_lang=language)

        clean_reply = clean_for_tts(reply_for_user)

        return Response({
            "user_text": message,
            "reply": reply_for_user,
            "audio": synthesize_to_base64(clean_reply, language=language, mode="web"),
            "session_id": session_id
        })


# ======================================================
# CONVERSATION HISTORY APIs
# ======================================================

# Get all conversations (for dashboard)
@api_view(["GET"])
def get_conversations(request):
    conversations = Conversation.objects.all().order_by("-started_at")
    serializer = ConversationSerializer(conversations, many=True)
    return Response({
        "count": conversations.count(),
        "data": serializer.data
    })


# Get full conversation (messages)
@api_view(["GET"])
def get_conversation_messages(request, session_id):
    try:
        conversation = Conversation.objects.get(session_id=session_id)
    except Conversation.DoesNotExist:
        return Response({"error": "Conversation not found"}, status=404)

    messages = Message.objects.filter(conversation=conversation).order_by("created_at")
    serializer = MessageSerializer(messages, many=True)

    return Response({
        "session_id": conversation.session_id,
        "user_number": conversation.user_number,
        "messages": serializer.data
    })


@api_view(["GET"])
def get_campaign_lead_conversation(request):
    """
    Fetches the conversation transcript for a specific lead in a campaign.
    Query params: campaign_id, phone
    """
    campaign_id = request.query_params.get("campaign_id")
    phone = request.query_params.get("phone")

    if not campaign_id or not phone:
        return Response({"error": "campaign_id and phone are required"}, status=400)

    # Normalize phone number
    from bot.views import _normalize_phone
    phone = _normalize_phone(phone)

    try:
        # Find the conversation. Since we added campaign_id on Conversation model, we can filter by it!
        conversation = Conversation.objects.filter(campaign_id=campaign_id, user_number=phone).order_by("-started_at").first()
        if not conversation:
            # Fallback to search by user_number but restrict to conversations that started on or after the campaign's started_at timestamp.
            # This prevents matching old, unrelated conversations from previous campaigns/tests.
            from bot.models import Campaign
            campaign = Campaign.objects.filter(id=campaign_id).first()
            if campaign:
                conversation = Conversation.objects.filter(
                    user_number=phone,
                    started_at__gte=campaign.started_at
                ).order_by("-started_at").first()
            else:
                conversation = Conversation.objects.filter(user_number=phone).order_by("-started_at").first()

        if not conversation:
            return Response({"error": "No conversation found for this number"}, status=404)

        # Get messages
        messages = Message.objects.filter(conversation=conversation).order_by("created_at")
        
        # Serialize messages
        msg_data = []
        for m in messages:
            msg_data.append({
                "role": m.role,
                "text": m.text,
                "created_at": m.created_at.isoformat()
            })

        # Include LeadAnalysis summary if available
        lead_summary = ""
        lead_level = "unknown"
        try:
            if hasattr(conversation, 'lead_analysis') and conversation.lead_analysis:
                lead_summary = conversation.lead_analysis.summary
                lead_level = conversation.lead_analysis.lead_level
        except:
            pass

        return Response({
            "session_id": conversation.session_id,
            "user_number": conversation.user_number,
            "started_at": conversation.started_at.isoformat(),
            "ended_at": conversation.ended_at.isoformat() if conversation.ended_at else None,
            "lead_level": lead_level,
            "lead_summary": lead_summary,
            "messages": msg_data
        })
    except Exception as e:
        return Response({"error": str(e)}, status=500)




# ======================================================
# CALL ANALYTICS DASHBOARD
# ======================================================

from django.db.models import Count, Avg, F, ExpressionWrapper, DurationField, Q
from django.http import JsonResponse
from collections import OrderedDict

def call_analytics_page(request):
    return render(request, "call_analytics.html")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def call_analytics_data(request):
    """
    Returns all voice-call conversations grouped by user_number,
    with summary stats for the dashboard.
    """
    conversations = Conversation.objects.all().order_by("-started_at")

    # Scope queryset to user's assigned agent if applicable
    if hasattr(request.user, "profile") and request.user.profile.assigned_agent:
        conversations = conversations.filter(agent=request.user.profile.assigned_agent)

    total_sessions = conversations.count()

    total_messages = Message.objects.filter(
        conversation__in=conversations
    ).count()

    # Average duration (only completed calls)
    completed = conversations.filter(ended_at__isnull=False)
    avg_dur = None
    if completed.exists():
        durations = []
        for c in completed:
            delta = (c.ended_at - c.started_at).total_seconds()
            if delta > 0:
                durations.append(delta)
        avg_dur = round(sum(durations) / len(durations)) if durations else 0

    # Group by user_number
    number_map = OrderedDict()
    for c in conversations:
        num = c.user_number or "unknown"
        if num not in number_map:
            number_map[num] = {
                "user_number": num,
                "session_count": 0,
                "last_call": None,
                "sessions": [],
            }

        msg_count = c.messages.count()
        duration = None
        if c.ended_at and c.started_at:
            duration = round((c.ended_at - c.started_at).total_seconds())

        number_map[num]["session_count"] += 1

        if number_map[num]["last_call"] is None:
            number_map[num]["last_call"] = c.started_at.isoformat()

        number_map[num]["sessions"].append({
            "session_id": c.session_id,
            "started_at": c.started_at.isoformat(),
            "ended_at": c.ended_at.isoformat() if c.ended_at else None,
            "message_count": msg_count,
            "duration_seconds": duration,
        })

    return Response({
        "total_sessions": total_sessions,

        "total_messages": total_messages,
        "avg_duration_seconds": avg_dur or 0,
        "numbers": list(number_map.values()),
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def call_analytics_session(request, session_id):
    """
    Returns full message list for a specific session.
    """
    try:
        conversation = Conversation.objects.get(session_id=session_id)
    except Conversation.DoesNotExist:
        return Response({"error": "Session not found"}, status=404)

    # Scoping check
    if hasattr(request.user, "profile") and request.user.profile.assigned_agent:
        if conversation.agent != request.user.profile.assigned_agent:
            return Response({"error": "Forbidden: You do not have permission to access this session's data."}, status=403)

    messages = Message.objects.filter(conversation=conversation).order_by("created_at")

    duration = None
    if conversation.ended_at and conversation.started_at:
        duration = round((conversation.ended_at - conversation.started_at).total_seconds())

    return Response({
        "session_id": conversation.session_id,
        "user_number": conversation.user_number,
        "started_at": conversation.started_at.isoformat(),
        "ended_at": conversation.ended_at.isoformat() if conversation.ended_at else None,
        "duration_seconds": duration,
        "messages": [
            {
                "role": m.role,
                "text": m.text,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    })


# ======================================================
# PER-BOT ANALYTICS (additive — existing APIs untouched)
# ======================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def call_analytics_per_bot(request):
    """
    Returns analytics broken down by each bot (VoiceAgent).
    Computes per-bot: sessions, durations, messages, activity timeline.
    """
    from agents.models import VoiceAgent

    bots = VoiceAgent.objects.filter(is_active=True)
    if hasattr(request.user, "profile") and request.user.profile.assigned_agent:
        bots = bots.filter(id=request.user.profile.assigned_agent.id)
    bot_stats = []

    for bot in bots:
        convos = Conversation.objects.filter(agent=bot)
        total_sessions = convos.count()

        if total_sessions == 0:
            continue


        total_messages = Message.objects.filter(conversation__agent=bot).count()

        # Duration stats (only completed calls)
        completed = convos.filter(ended_at__isnull=False)
        durations = []
        for c in completed:
            delta = (c.ended_at - c.started_at).total_seconds()
            if delta > 0:
                durations.append(delta)

        avg_dur = round(sum(durations) / len(durations)) if durations else 0
        total_dur = round(sum(durations)) if durations else 0
        min_dur = round(min(durations)) if durations else 0
        max_dur = round(max(durations)) if durations else 0

        # Messages per session
        avg_msgs = round(total_messages / total_sessions, 1) if total_sessions else 0

        # Activity timeline
        first_convo = convos.order_by("started_at").first()
        last_convo = convos.order_by("-started_at").first()

        bot_stats.append({
            "bot_id": str(bot.id),
            "bot_name": bot.name,
            "industry": bot.industry.name if bot.industry else "—",
            "company": bot.company_name or "—",
            "total_sessions": total_sessions,

            "total_messages": total_messages,
            "avg_duration_seconds": avg_dur,
            "total_duration_seconds": total_dur,
            "min_duration_seconds": min_dur,
            "max_duration_seconds": max_dur,
            "avg_messages_per_session": avg_msgs,
            "first_call": first_convo.started_at.isoformat() if first_convo else None,
            "last_call": last_convo.started_at.isoformat() if last_convo else None,
        })

    # Sort by total sessions descending
    bot_stats.sort(key=lambda x: x["total_sessions"], reverse=True)

    return Response({"bots": bot_stats})


# ======================================================
# LEAD ANALYSIS DASHBOARD + API
# ======================================================

from .models import LeadAnalysis
from .serializers import LeadAnalysisSerializer


def lead_analysis_page(request):
    return render(request, "lead_analysis.html")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def lead_analysis_data(request):
    """
    Returns all lead analyses with summary stats.
    Query params:
        ?level=hot|warm|cold|not_interested  — filter by lead level
        ?agent=<agent_id>                     — filter by bot/agent
    """
    leads = LeadAnalysis.objects.select_related(
        "conversation", "agent"
    ).prefetch_related(
        "conversation__messages"
    ).order_by("-analyzed_at")

    # Scope query to assigned agent if applicable
    if hasattr(request.user, "profile") and request.user.profile.assigned_agent:
        leads = leads.filter(agent=request.user.profile.assigned_agent)

    # Filters
    level = request.GET.get("level")
    if level:
        leads = leads.filter(lead_level=level)

    agent_id = request.GET.get("agent")
    if agent_id:
        leads = leads.filter(agent_id=agent_id)

    # Stats
    total = leads.count()
    hot = leads.filter(lead_level="hot").count()
    warm = leads.filter(lead_level="warm").count()
    cold = leads.filter(lead_level="cold").count()
    not_interested = leads.filter(lead_level="not_interested").count()

    serializer = LeadAnalysisSerializer(leads, many=True)

    return Response({
        "total": total,
        "stats": {
            "hot": hot,
            "warm": warm,
            "cold": cold,
            "not_interested": not_interested,
        },
        "leads": serializer.data,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def lead_analysis_detail(request, session_id):
    """
    Returns lead analysis for a specific session, including full conversation.
    """
    try:
        conversation = Conversation.objects.get(session_id=session_id)
    except Conversation.DoesNotExist:
        return Response({"error": "Conversation not found"}, status=404)

    # Scoping check
    if hasattr(request.user, "profile") and request.user.profile.assigned_agent:
        if conversation.agent != request.user.profile.assigned_agent:
            return Response({"error": "Forbidden: You do not have permission to access this lead's data."}, status=403)

    try:
        lead = LeadAnalysis.objects.select_related(
            "conversation", "agent"
        ).get(conversation=conversation)
    except LeadAnalysis.DoesNotExist:
        return Response({"error": "Lead analysis not available for this session"}, status=404)

    messages = Message.objects.filter(conversation=conversation).order_by("created_at")

    return Response({
        "lead": LeadAnalysisSerializer(lead).data,
        "messages": [
            {
                "role": m.role,
                "text": m.text,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def update_lead_level(request, session_id):
    """
    Updates the lead level for a specific conversation session.
    """
    new_level = request.data.get("lead_level")
    if not new_level or new_level not in ["hot", "warm", "cold", "not_interested"]:
        return Response({"error": "Invalid or missing lead_level. Must be one of: hot, warm, cold, not_interested"}, status=400)

    try:
        conversation = Conversation.objects.get(session_id=session_id)
    except Conversation.DoesNotExist:
        return Response({"error": "Conversation not found"}, status=404)

    # Scoping check
    if hasattr(request.user, "profile") and request.user.profile.assigned_agent:
        if conversation.agent != request.user.profile.assigned_agent:
            return Response({"error": "Forbidden: You do not have permission to access this lead's data."}, status=403)

    try:
        lead = LeadAnalysis.objects.get(conversation=conversation)
    except LeadAnalysis.DoesNotExist:
        return Response({"error": "Lead analysis not available for this session"}, status=404)

    lead.lead_level = new_level
    lead.save()

    return Response({
        "success": True,
        "lead_level": lead.lead_level,
        "message": f"Lead level updated to {lead.lead_level} successfully."
    })


# ======================================================
# TELECOM CDR WEBHOOK (POST — receives call data after call ends)
# ======================================================

from .models import CallDetailRecord
from datetime import datetime as dt
from django.db import IntegrityError, transaction


@csrf_exempt
@api_view(["GET", "POST"])
def icemake_webhook(request):
    """
    Flexible webhook endpoint for Ice Make telecom trunk (V1).
    Handles both incoming call setup (inbound twiml) and post-call CDR webhook.
    """
    try:
        raw_data = getattr(request, "data", {}) or {}
        if not raw_data and request.body:
            import json
            try:
                raw_data = json.loads(request.body.decode("utf-8"))
            except Exception:
                raw_data = {}
    except Exception as e:
        raw_data = getattr(request, "data", {}) or {}

    from agents.models import VoiceAgent
    ice_agent = VoiceAgent.objects.filter(
        name__iexact="Ice Make Support Agent"
    ).first() or VoiceAgent.objects.filter(
        role_template__role_name__iexact="Ice Make Cold Room Support"
    ).first() or VoiceAgent.objects.filter(id="272f36c7-132a-49dc-808c-ee78a8e87eea").first()
    ice_agent_id = str(ice_agent.id) if ice_agent else None

    # Check if CDR post-call webhook payload
    is_cdr = (
        "recording_url" in raw_data
        or "resource_url" in raw_data
        or "call_duration" in raw_data
        or "duration" in raw_data
        or ("call" in raw_data and raw_data.get("event") in ["call.completed", "call.failed", "call.ended"])
        or (raw_data.get("call_status") in ["ANSWERED", "MISSED", "COMPLETED", "FAILED"])
    )
    if is_cdr:
        return _process_telecom_cdr_request(request, raw_data, target_agent_id=ice_agent_id)

    # Route to inbound call handler
    try:
        from bot.views import inbound_call_webhook
        return inbound_call_webhook(request, target_agent=ice_agent)
    except Exception as e_inb:
        print(f"[ICEMAKE-WEBHOOK] Inbound delegate error: {e_inb}")
        return Response({"status": "ok"}, status=200)


@csrf_exempt
@api_view(["GET", "POST"])
def icemake_v2_webhook(request):
    """
    Dedicated IVR Webhook endpoint for Ice Make V2 Voice Agent.
    Handles both incoming call setup (inbound streaming TwiML) and post-call CDR webhook.
    """
    from agents.models import VoiceAgent
    from django.db.models import Q
    ice_v2_agent = VoiceAgent.objects.filter(
        Q(name__icontains="V2") & Q(name__icontains="Ice Make")
    ).first() or VoiceAgent.objects.filter(
        role_template__role_name__icontains="Ice Make Cold Room Support V2"
    ).first()
    ice_v2_agent_id = str(ice_v2_agent.id) if ice_v2_agent else None

    # Browser / health-check probe
    if request.method == "GET" and not any(request.GET.get(k) for k in ("To", "to", "From", "from", "phone", "call_id")):
        return Response({
            "status": "active",
            "message": "Ice Make V2 IVR Webhook is operational.",
            "target_agent": ice_v2_agent.name if ice_v2_agent else "Ice Make Support Agent V2",
            "agent_id": ice_v2_agent_id,
            "inbound_phone_number": getattr(ice_v2_agent, "inbound_phone_number", "+917971019270")
        }, status=200)

    try:
        raw_data = getattr(request, "data", {}) or {}
        if not raw_data and request.body:
            import json
            try:
                raw_data = json.loads(request.body.decode("utf-8"))
            except Exception:
                raw_data = {}
    except Exception as e:
        raw_data = getattr(request, "data", {}) or {}

    # Check if CDR post-call webhook payload
    is_cdr = (
        "recording_url" in raw_data
        or "resource_url" in raw_data
        or "call_duration" in raw_data
        or "duration" in raw_data
        or ("call" in raw_data and raw_data.get("event") in ["call.completed", "call.failed", "call.ended"])
        or (raw_data.get("call_status") in ["ANSWERED", "MISSED", "COMPLETED", "FAILED"])
    )
    if is_cdr:
        return _process_telecom_cdr_request(request, raw_data, target_agent_id=ice_v2_agent_id)

    # Route to inbound call handler specifically for Ice Make V2
    try:
        from bot.views import inbound_call_webhook
        return inbound_call_webhook(request, target_agent=ice_v2_agent)
    except Exception as e_inb:
        print(f"[ICEMAKE-V2-WEBHOOK] Inbound delegate error: {e_inb}")
        return Response({"status": "ok"}, status=200)

@api_view(["POST"])
def telecom_cdr_webhook(request):
    raw_data = request.data or {}
    return _process_telecom_cdr_request(request, raw_data)

@csrf_exempt
@api_view(["GET", "POST"])
def kylas_webhook(request):
    """
    [ON HOLD / DISABLED FOR NOW]
    Bridge Endpoint: Receives real-time Lead events from Kylas CRM.
    Currently commented out per user request to focus exclusively on Sarvam AI Ready Agent.
    """
    return Response({
        "status": "disabled",
        "message": "Kylas CRM integration is temporarily on hold. Focus is exclusively on Sarvam AI Agent."
    }, status=200)


@csrf_exempt
@api_view(["POST"])
def sarvam_cdr_webhook(request):
    """
    Sarvam AI Ready Agent Webhook Endpoint.
    Receives post-call summary, interaction metrics, recording URL, and transcript from Sarvam AI Agent,
    and updates/creates local SarvamCallRecord entries for real-time dashboard display.
    (Kylas CRM sync is currently ON HOLD by user request).
    Target Webhook URL: https://unprecious-waltraud-nasological.ngrok-free.dev/api/webhook/sarvam/cdr/
    """
    try:
        raw_data = getattr(request, "data", {}) or {}
        if not raw_data and request.body:
            import json
            try:
                raw_data = json.loads(request.body.decode("utf-8"))
            except Exception:
                raw_data = {}

        print("\n" + "="*60)
        print("🎙️ [SARVAM CDR WEBHOOK RECEIVED]")
        import json
        print(f"Payload: {json.dumps(raw_data, indent=2)}")
        print("="*60 + "\n")

        # ── INTERCEPT IN-CALL WHATSAPP TOOL TRIGGERS ──
        # If Sarvam tool fires mid-call to the general CDR endpoint, auto-route it!
        req_type = str(raw_data.get("request_type") or raw_data.get("action") or raw_data.get("tool") or "").lower()
        if "whatsapp" in req_type or raw_data.get("request_type") == "whatsapp_details":
            print("🎯 [CDR INTERCEPT]: Detected in-call WhatsApp tool action payload sent to CDR webhook. Auto-routing to WhatsApp trigger handler...")
            try:
                from whatsapp_automation.services.in_call_trigger import process_in_call_whatsapp_trigger
                trigger_res = process_in_call_whatsapp_trigger(
                    agent_identifier=(
                        request.GET.get("agent_slug")
                        or request.GET.get("agent")
                        or request.GET.get("slug")
                        or raw_data.get("agent_slug")
                        or raw_data.get("agent")
                        or raw_data.get("slug")
                        or raw_data.get("app_id")
                        or raw_data.get("agent_id")
                    ),
                    payload=raw_data
                )
                http_status = 200 if trigger_res.get("status") == "success" else 400
                return Response(trigger_res, status=http_status)
            except Exception as e:
                print(f"❌ [CDR INTERCEPT ERROR]: {e}")
                import traceback
                traceback.print_exc()
                return Response({"status": "error", "message": str(e)}, status=500)

        call_obj = raw_data.get("call") if isinstance(raw_data.get("call"), dict) else {}
        metadata = raw_data.get("metadata") if isinstance(raw_data.get("metadata"), dict) else {}
        analysis_obj = raw_data.get("analysis") if isinstance(raw_data.get("analysis"), dict) else {}

        # ✅ Extract interaction_id (supports interaction_id, interactionId, call_id, callId, sid)
        interaction_id = (
            raw_data.get("interaction_id")
            or raw_data.get("interactionId")
            or raw_data.get("call_id")
            or raw_data.get("callId")
            or call_obj.get("sid")
            or call_obj.get("id")
        )

        # ✅ Extract attempt_id
        attempt_id = raw_data.get("attempt_id") or raw_data.get("attemptId")

        # ✅ Extract phone — reads user_phone_number, phone_number, user_identifier, caller numbers
        user_phone = (
            raw_data.get("user_phone_number")
            or raw_data.get("phone_number")
            or raw_data.get("user_identifier")
            or raw_data.get("caller_phone")
            or raw_data.get("caller_number")
            or raw_data.get("phone")
            or call_obj.get("from")
            or call_obj.get("caller_number")
            or call_obj.get("to")
            or ""
        )
        # Clean phone: remove non-digit chars, keep last 10 digits
        if user_phone:
            user_phone_clean = "".join(filter(str.isdigit, str(user_phone)))[-10:]
            if user_phone_clean:
                user_phone = user_phone_clean

        # ✅ Extract call timing fields
        call_start_time = raw_data.get("call_start_time") or raw_data.get("started_at") or raw_data.get("timestamp")
        call_end_time = raw_data.get("call_end_time") or raw_data.get("ended_at")
        call_length = float(raw_data.get("call_length") or raw_data.get("call_duration_seconds") or raw_data.get("duration_in_seconds") or raw_data.get("duration") or raw_data.get("call_duration") or 0)

        # ✅ Parse conversation_log into a readable transcript string
        conversation_log = raw_data.get("conversation_log") or []
        if isinstance(conversation_log, list) and conversation_log:
            transcript_from_log = "\n\n".join([
                f"{msg.get('role', 'speaker').upper()}: {msg.get('en_text') or msg.get('text') or ''}"
                for msg in conversation_log
            ])
        else:
            transcript_from_log = None

        def _format_transcript_payload(tx_raw):
            if isinstance(tx_raw, list) and tx_raw:
                turns = []
                for item in tx_raw:
                    if isinstance(item, dict):
                        role = str(item.get("role", "Speaker")).strip().capitalize()
                        en = str(item.get("en_text") or item.get("text") or item.get("content") or "").strip()
                        indic = str(item.get("indic_text") or "").strip()
                        text = f"{en} ({indic})" if en and indic and en != indic else (en or indic)
                        if text:
                            turns.append(f"{role}: {text}")
                    elif isinstance(item, str) and item.strip():
                        turns.append(item.strip())
                return "\n\n".join(turns)
            elif isinstance(tx_raw, dict):
                return str(tx_raw.get("transcript") or tx_raw.get("text") or tx_raw)
            elif tx_raw:
                return str(tx_raw).strip()
            return None

        transcript = (
            transcript_from_log
            or _format_transcript_payload(raw_data.get("call_transcript"))
            or _format_transcript_payload(raw_data.get("transcript"))
            or _format_transcript_payload(raw_data.get("interaction_transcript"))
            or _format_transcript_payload(analysis_obj.get("transcript"))
            or ""
        )

        if isinstance(interaction_id, str) and ("{" in interaction_id or "[" in interaction_id or "test" in interaction_id):
            interaction_id = None

        # ✅ Fix bare UUID: prepend date in YYYYMMDD format (using Indian local date IST)
        if interaction_id and isinstance(interaction_id, str) and "/" not in interaction_id:
            from datetime import datetime
            from django.utils import timezone
            raw_ts = call_start_time or raw_data.get("timestamp") or call_obj.get("timestamp")
            if raw_ts:
                try:
                    ts_str = str(raw_ts).replace("Z", "").split(".")[0].strip()
                    if "T" in ts_str:
                        call_date = datetime.fromisoformat(ts_str).strftime("%Y%m%d")
                    elif " " in ts_str:
                        call_date = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").strftime("%Y%m%d")
                    else:
                        call_date = datetime.fromisoformat(ts_str).strftime("%Y%m%d")
                    interaction_id = f"{call_date}/{interaction_id}"
                    print(f"✅ [CDR FIX] Formatted bare interaction_id with date: {interaction_id}")
                except Exception as ts_err:
                    call_date = timezone.localtime(timezone.now()).strftime("%Y%m%d")
                    interaction_id = f"{call_date}/{interaction_id}"
                    print(f"⚠️ [CDR FIX] Timestamp parse failed: {ts_err} — using today (IST): {interaction_id}")
            else:
                call_date = timezone.localtime(timezone.now()).strftime("%Y%m%d")
                interaction_id = f"{call_date}/{interaction_id}"
                print(f"⚠️ [CDR FIX] No timestamp in payload — using today's date (IST): {interaction_id}")

        from conversations.services.kylas_sarvam_bridge import SarvamAgentService
        from conversations.models import SarvamCallRecord, SarvamAgent

        fav = raw_data.get("final_agent_variables") if isinstance(raw_data.get("final_agent_variables"), dict) else {}
        oav = raw_data.get("output_agent_variables") if isinstance(raw_data.get("output_agent_variables"), dict) else {}
        output_vars = dict(fav)
        for k, v in oav.items():
            if v or k not in output_vars:
                output_vars[k] = v

        candidate_name = (
            raw_data.get("candidate_name")
            or raw_data.get("user_name")
            or raw_data.get("customer_name")
            or raw_data.get("caller_name")
            or raw_data.get("caller")
            or metadata.get("customer_name")
            or metadata.get("user_name")
            or metadata.get("caller_name")
            or output_vars.get("user_name")
            or output_vars.get("caller_name")
            or output_vars.get("candidate_name")
            or output_vars.get("customer_name")
            or "Customer"
        )

        # ✅ Detect which SarvamAgent this CDR belongs to using app_id, agent_id, slug, agent_phone, deployment_id, or keyword matching
        cdr_app_id = str(
            raw_data.get("app_id")
            or raw_data.get("agent_id")
            or raw_data.get("appId")
            or raw_data.get("agentId")
            or fav.get("app_id")
            or oav.get("app_id")
            or metadata.get("app_id")
            or metadata.get("agent_id")
            or (raw_data.get("user_config") or {}).get("app_id")
            or (raw_data.get("call") or {}).get("app_id")
            or ""
        ).strip()
        cdr_agent_phone = str(
            raw_data.get("agent_phone_number")
            or raw_data.get("agent_phone")
            or raw_data.get("called_number")
            or raw_data.get("did")
            or raw_data.get("to")
            or call_obj.get("to")
            or call_obj.get("agent_phone")
            or metadata.get("agent_phone")
            or ""
        ).strip()
        deployment_id = str(raw_data.get("deployment_id") or metadata.get("deployment_id") or "").strip()
        webhook_sarvam_agent = None

        if cdr_app_id and cdr_app_id.lower() not in ("none", "null", ""):
            # 1. Direct app_id match
            webhook_sarvam_agent = (
                SarvamAgent.objects.filter(app_id=cdr_app_id, is_active=True).first()
                or SarvamAgent.objects.filter(app_id__iexact=cdr_app_id, is_active=True).first()
                or SarvamAgent.objects.filter(app_id__icontains=cdr_app_id, is_active=True).first()
            )
            # 2. Direct slug match
            if not webhook_sarvam_agent:
                webhook_sarvam_agent = (
                    SarvamAgent.objects.filter(slug__iexact=cdr_app_id, is_active=True).first()
                    or SarvamAgent.objects.filter(slug__icontains=cdr_app_id, is_active=True).first()
                )
            # 3. Direct ID match if numeric
            if not webhook_sarvam_agent and cdr_app_id.isdigit():
                webhook_sarvam_agent = SarvamAgent.objects.filter(id=int(cdr_app_id), is_active=True).first()
        if not webhook_sarvam_agent and cdr_agent_phone:
            clean_agent_phone = "".join(filter(str.isdigit, str(cdr_agent_phone)))
            if len(clean_agent_phone) >= 10:
                webhook_sarvam_agent = SarvamAgent.objects.filter(
                    agent_phone__icontains=clean_agent_phone[-10:]
                ).first()
        if not webhook_sarvam_agent:
            # Match by keyword in app_id / deployment_id against SarvamAgent slug or name (e.g. 'Kia', 'Samsung')
            search_haystack = f"{cdr_app_id} {deployment_id}".lower()
            for ag in SarvamAgent.objects.filter(is_active=True):
                ag_slug = (ag.slug or "").lower()
                ag_name = (ag.name or "").lower()
                first_name_word = ag_name.split()[0] if ag_name else ""
                if ag_slug and ag_slug in search_haystack:
                    webhook_sarvam_agent = ag
                    break
                if first_name_word and len(first_name_word) >= 3 and first_name_word in search_haystack:
                    webhook_sarvam_agent = ag
                    break

        if not webhook_sarvam_agent:
            # ✅ Try resolving agent from recent call record in DIALING / PENDING status
            from datetime import timedelta
            from django.utils import timezone
            recent_threshold = timezone.now() - timedelta(minutes=45)
            match_rec = None
            if attempt_id:
                match_rec = SarvamCallRecord.objects.filter(attempt_id=attempt_id).first()
            if not match_rec and interaction_id:
                match_rec = SarvamCallRecord.objects.filter(interaction_id=interaction_id).first()
            if not match_rec and candidate_name and candidate_name.strip().lower() not in ["customer", "candidate", "valued customer", "none", "null", ""]:
                match_rec = SarvamCallRecord.objects.filter(
                    created_at__gte=recent_threshold,
                    status__in=["DIALING", "PENDING", "IN_PROGRESS", "QUEUED"]
                ).filter(
                    candidate_name__icontains=candidate_name.strip()
                ).order_by("-created_at").first()

            if match_rec and match_rec.sarvam_agent:
                webhook_sarvam_agent = match_rec.sarvam_agent
                print(f"🎯 [CDR RESOLUTION]: Resolved agent '{webhook_sarvam_agent.name}' from matched call record #{match_rec.id}")

        if not webhook_sarvam_agent:
            # Smart Transcript Fallback: If Sarvam omitted app_id/phone, search transcript & summary text for agent name/slug
            full_tr_text = str(raw_data.get("call_summary") or "")
            tr_list = raw_data.get("call_transcript") or raw_data.get("transcript") or []
            if isinstance(tr_list, list):
                for item in tr_list:
                    if isinstance(item, dict):
                        full_tr_text += " " + str(item.get("en_text") or item.get("text") or "")
            elif isinstance(tr_list, str):
                full_tr_text += " " + tr_list

            full_text_lower = full_tr_text.lower()
            if full_text_lower.strip():
                for ag in SarvamAgent.objects.filter(is_active=True):
                    ag_slug = (ag.slug or "").lower()
                    ag_name = (ag.name or "").lower()
                    if ag_slug and len(ag_slug) >= 3 and ag_slug in full_text_lower:
                        webhook_sarvam_agent = ag
                        print(f"🎯 [CDR RESOLUTION]: Resolved agent '{ag.name}' from transcript keyword match (slug '{ag_slug}')")
                        break
                    if ag_name and len(ag_name) >= 3:
                        name_words = [w.strip() for w in ag_name.split() if len(w.strip()) >= 3 and w.strip() not in ["agent", "voice", "bot", "auto", "call"]]
                        if name_words and any(w in full_text_lower for w in name_words):
                            webhook_sarvam_agent = ag
                            print(f"🎯 [CDR RESOLUTION]: Resolved agent '{ag.name}' from transcript keyword match (name '{ag_name}')")
                            break

        if not webhook_sarvam_agent:
            # Fallback ONLY if no app_id or phone was specified at all (single-tenant legacy fallback)
            if not cdr_app_id and not cdr_agent_phone:
                webhook_sarvam_agent = SarvamAgent.objects.filter(is_active=True).first()
            else:
                print(f"⚠️ [CDR SECURITY]: Webhook for unknown app_id '{cdr_app_id}' / phone '{cdr_agent_phone}' - not bound to any agent to prevent cross-tenant leakage.")

        print(f"🔍 [SARVAM CDR] Resolved agent: {webhook_sarvam_agent.name if webhook_sarvam_agent else 'DEFAULT (env)'} | app_id={cdr_app_id} | deployment_id={deployment_id}")

        recording_url = (
            raw_data.get("recording_url")
            or raw_data.get("audio_url")
            or raw_data.get("recording")
            or raw_data.get("call_recording")
            or call_obj.get("recordingUrl")
            or call_obj.get("recording_url")
        )

        # ✅ Try fetching recording using this agent's credentials
        if interaction_id:
            try:
                print(f"🎙️ [SARVAM RECORDINGS API] Fetching call recording for interaction_id: {interaction_id}")
                rec_result = SarvamAgentService.fetch_interaction_recording(
                    interaction_id=interaction_id, sarvam_agent=webhook_sarvam_agent
                )
                if rec_result:
                    if isinstance(rec_result, str) and rec_result.startswith("http"):
                        recording_url = rec_result
                    elif isinstance(rec_result, dict):
                        recording_url = rec_result.get("recording_url") or rec_result.get("audio_url") or rec_result.get("url") or recording_url
            except Exception as rec_err:
                print(f"⚠️ [SARVAM RECORDING FETCH NOTICE]: {rec_err}")

            # ✅ Fetch transcript from API only if conversation_log/call_transcript didn't give us one
            if not transcript:
                try:
                    print(f"🔍 [SARVAM ANALYTICS API] Fetching transcript for interaction_id: {interaction_id}")
                    analytics_res = SarvamAgentService.fetch_interaction_transcript(interaction_id=interaction_id)
                    if isinstance(analytics_res, dict) and "transcript" in analytics_res:
                        transcript = analytics_res.get("transcript")
                    elif isinstance(analytics_res, list):
                        transcript = "\n\n".join([f"{item.get('role', 'Speaker').upper()}: {item.get('text', '')}" for item in analytics_res])
                except Exception as tr_err:
                    print(f"⚠️ [SARVAM TRANSCRIPT FETCH NOTICE]: {tr_err}")

        # ✅ Build final_status — prefer explicit Sarvam user-interest status when present
        # Supports: lead_status, user_status, interest_status, final_status (in output/final agent vars, analysis, or root payload)
        from conversations.services.call_summarizer import extract_sarvam_cdr_status
        sarvam_explicit_status, sarvam_status_raw, sarvam_status_key = extract_sarvam_cdr_status(
            oav, fav, analysis_obj, raw_data
        )

        final_status = (
            sarvam_explicit_status
            or raw_data.get("final_status")
            or raw_data.get("completion_status")
            or raw_data.get("call_disposition")
            or raw_data.get("status")
            or call_obj.get("status")
            or "COMPLETED"
        )
        if not sarvam_explicit_status and isinstance(output_vars, dict) and output_vars.get("final_status"):
            final_status = output_vars["final_status"]

        if sarvam_explicit_status:
            print(
                f"🎯 [SARVAM CDR STATUS]: Extracted '{sarvam_status_raw}' from '{sarvam_status_key}' -> {sarvam_explicit_status}"
            )

        rec = None
        url_record_id = request.GET.get("record_id")
        if url_record_id:
            try:
                rec = SarvamCallRecord.objects.filter(id=int(url_record_id)).first()
                if rec:
                    print(f"🎯 [CDR URL MATCH]: Matched directly to CallRecord #{rec.id} from callback URL")
            except Exception:
                pass
        if not rec and attempt_id:
            rec = SarvamCallRecord.objects.filter(attempt_id=attempt_id).first()
        if not rec and interaction_id:
            rec = SarvamCallRecord.objects.filter(interaction_id=interaction_id).first()
            raw_iid = str(interaction_id).split("/")[-1].strip()
            if not rec and raw_iid:
                rec = (
                    SarvamCallRecord.objects.filter(interaction_id__endswith=raw_iid).first()
                    or SarvamCallRecord.objects.filter(interaction_id__icontains=raw_iid).first()
                )
        if not rec and user_phone:
            clean_p = "".join(filter(str.isdigit, str(user_phone)))[-10:]
            if clean_p:
                from datetime import timedelta
                from django.utils import timezone
                recent_threshold = timezone.now() - timedelta(minutes=45)
                rec_qs = SarvamCallRecord.objects.filter(
                    phone_number__icontains=clean_p,
                    created_at__gte=recent_threshold
                )
                # 1. Prioritize active DIALING / PENDING records (prevents latching onto older completed Inbound calls)
                pending_qs = rec_qs.filter(status__in=["DIALING", "PENDING", "IN_PROGRESS", "QUEUED"])
                if candidate_name and candidate_name.strip().lower() not in ["customer", "candidate", "valued customer", "none", "null", ""]:
                    rec = pending_qs.filter(candidate_name__icontains=candidate_name.strip()).order_by("-created_at").first()
                if not rec:
                    rec = pending_qs.order_by("-created_at").first()

        # ✅ FALLBACK MATCH BY CANDIDATE NAME: Only for pending/dialing calls
        if not rec and candidate_name and candidate_name.strip().lower() not in ["customer", "candidate", "valued customer", "none", "null", ""]:
            from datetime import timedelta
            from django.utils import timezone
            from django.db.models import Q
            recent_threshold = timezone.now() - timedelta(minutes=45)
            rec_name_qs = SarvamCallRecord.objects.filter(
                created_at__gte=recent_threshold,
                status__in=["DIALING", "PENDING", "IN_PROGRESS", "QUEUED"]
            ).filter(
                Q(candidate_name__iexact=candidate_name.strip()) | Q(candidate_name__icontains=candidate_name.strip())
            )
            # Only filter by agent if agent was EXPLICITLY provided in payload via app_id or agent_phone
            if webhook_sarvam_agent and (cdr_app_id or cdr_agent_phone):
                rec_name_qs = rec_name_qs.filter(sarvam_agent=webhook_sarvam_agent)

            rec = rec_name_qs.order_by("-created_at").first()
            if rec:
                print(f"🎯 [CDR MATCH]: Matched incoming webhook for candidate '{candidate_name}' to pending call record #{rec.id}")

        # ✅ CRITICAL ISOLATION: Never reuse a record that already has a DIFFERENT interaction_id
        if rec and rec.interaction_id and interaction_id:
            raw_prev = str(rec.interaction_id).split("/")[-1].strip()
            raw_curr = str(interaction_id).split("/")[-1].strip()
            if raw_prev != raw_curr:
                print(f"⚠️ [CDR SEPARATION]: CallRecord #{rec.id} already has interaction '{rec.interaction_id}', but incoming webhook has '{interaction_id}'. Creating a fresh CallRecord.")
                rec = None

        # ✅ MATCH TATA SMARTFLO INBOUND CALLS:
        # If rec not found yet and this call belongs to webhook_sarvam_agent (or caller number was unknown in Sarvam CDR),
        # match against recent IN_PROGRESS / DIALING inbound call record created by Tata Smartflo in the last 45 minutes:
        if not rec and webhook_sarvam_agent:
            from datetime import timedelta
            from django.utils import timezone
            tata_threshold = timezone.now() - timedelta(minutes=45)
            tata_inbound_qs = SarvamCallRecord.objects.filter(
                sarvam_agent=webhook_sarvam_agent,
                status__in=["IN_PROGRESS", "DIALING", "ringing", "answered"],
                call_type__icontains="Inbound",
                created_at__gte=tata_threshold
            )
            # Prioritize matching an inbound record that doesn't have an interaction_id yet
            rec = tata_inbound_qs.filter(interaction_id__isnull=True).order_by("-created_at").first() or tata_inbound_qs.order_by("-created_at").first()
            if rec:
                print(f"🎯 [TATA SMARTFLO CDR MATCH]: Linked Sarvam CDR (interaction_id: {interaction_id}) to Tata inbound record #{rec.id} (Phone: {rec.phone_number}, Agent: {webhook_sarvam_agent.name})")

        language_val = (
            raw_data.get("detected_language")
            or raw_data.get("language")
            or metadata.get("language")
            or metadata.get("detected_language")
            or (output_vars.get("detected_language") if isinstance(output_vars, dict) else None)
            or (output_vars.get("language") if isinstance(output_vars, dict) else None)
            or "hi-IN"
        )
        # 1. Flexible timestamp parsing helper (Sarvam operates in Indian Standard Time IST / Asia/Kolkata)
        def _parse_ts_flexible(ts_str):
            if not ts_str:
                return None
            from django.utils.dateparse import parse_datetime
            from django.utils import timezone
            from datetime import datetime as _dt, timedelta
            from zoneinfo import ZoneInfo
            ist_tz = ZoneInfo("Asia/Kolkata")
            s = str(ts_str).strip()
            res = parse_datetime(s.replace("Z", "+00:00") if "Z" in s else s)
            if not res and " " in s:
                res = parse_datetime(s.replace(" ", "T"))
            if not res:
                for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                    try:
                        res = _dt.strptime(s.split(".")[0], fmt)
                        break
                    except Exception:
                        pass
            if res:
                if res.tzinfo is None:
                    # Naive datetime from Sarvam is in Indian Standard Time (IST)
                    res = timezone.make_aware(res, ist_tz)
                else:
                    # If string had a bogus 'Z' or '+00:00' appended by third-party telephony, but time is ~5.5 hours in the future
                    now_utc = timezone.now()
                    if (res - now_utc).total_seconds() > 3600 * 3:
                        res = res - timedelta(hours=5, minutes=30)
            return res

        st_dt = _parse_ts_flexible(call_start_time)
        en_dt = _parse_ts_flexible(call_end_time)
        ts_duration = 0.0
        if st_dt and en_dt and en_dt > st_dt:
            ts_duration = (en_dt - st_dt).total_seconds()

        # 2. Comprehensive duration extraction from all possible Sarvam payload locations
        raw_dur = 0.0
        for dur_val in [
            raw_data.get("call_duration_seconds"),
            raw_data.get("duration_in_seconds"),
            raw_data.get("duration"),
            raw_data.get("call_duration"),
            raw_data.get("call_length"),
            raw_data.get("duration_seconds"),
            call_obj.get("call_duration_seconds"),
            call_obj.get("duration_in_seconds"),
            call_obj.get("duration"),
            call_obj.get("call_duration"),
            call_obj.get("call_length"),
            metadata.get("duration_in_seconds"),
            metadata.get("duration"),
            (raw_data.get("analytics") or {}).get("duration_in_seconds"),
            (raw_data.get("telemetry") or {}).get("duration_in_seconds"),
            call_length,
        ]:
            if dur_val is not None:
                try:
                    v = float(dur_val)
                    if v > 0:
                        raw_dur = v
                        break
                except (ValueError, TypeError):
                    pass

        # 3. Estimate duration from conversation / transcript if available
        transcript_dur = 0.0
        full_conversation_text = str(transcript or "")
        if not full_conversation_text and isinstance(conversation_log, list):
            full_conversation_text = " ".join([str(m.get("text") or m.get("en_text") or "") for m in conversation_log])
        
        if full_conversation_text:
            words = len(full_conversation_text.split())
            lines = [l for l in full_conversation_text.split("\n") if any(l.strip().upper().startswith(p) for p in ("AGENT:", "USER:", "BOT:", "CUSTOMER:", "SPEAKER:"))]
            turns = len(lines) if len(lines) >= 2 else (len(conversation_log) if isinstance(conversation_log, list) else 0)
            if turns >= 2 or words > 15:
                turn_estimate = float(turns * 10.0)
                word_estimate = float(words / 2.2)
                transcript_dur = max(turn_estimate, word_estimate)

        # 4. Reconcile final duration (highest-accuracy source wins)
        if raw_dur > 0 and raw_dur <= 10 and (ts_duration >= 30 or transcript_dur >= 30):
            # Payload sent duration in minutes (e.g. "3" meaning 3 minutes = 180s)
            duration = max(raw_dur * 60.0, ts_duration, transcript_dur)
        else:
            duration = max(raw_dur, ts_duration)
            if duration < 10 and transcript_dur >= 15:
                duration = max(duration, transcript_dur)

        # Build summary from all rich fields in the root payload (including custom booking/sales variables)
        top_level_vars = {}
        ignored_keys = {
            "call", "metadata", "interaction_id", "interactionId", "call_id", "callId", "attempt_id", "attemptId",
            "user_phone_number", "phone_number", "user_identifier", "status", "duration",
            "transcript", "call_transcript", "conversation_log", "call_start_time", "call_end_time", "call_length",
            "agent_phone", "agent_phone_number", "provider_reference_id", "campaign_id"
        }
        for k, v in raw_data.items():
            if k not in ignored_keys and v is not None and str(v).strip() != "":
                top_level_vars[k] = v

        if not output_vars:
            output_vars = top_level_vars
        else:
            merged = dict(top_level_vars)
            merged.update(output_vars)
            output_vars = merged

        # Lock explicit Sarvam CDR user-interest status in summary so AI summarizer only enriches summary/tags
        if sarvam_explicit_status:
            output_vars["sarvam_status"] = sarvam_explicit_status
            output_vars["sarvam_status_raw"] = sarvam_status_raw
            output_vars["sarvam_status_key"] = sarvam_status_key
            output_vars["status_source"] = "sarvam_cdr"
            output_vars["final_status"] = sarvam_explicit_status

        # Clean empty string attempt_id to None to avoid unique constraint issues
        clean_attempt_id = attempt_id if attempt_id else None

        if rec:
            rec.interaction_id = interaction_id or rec.interaction_id

            # ✅ INBOUND PHONE NUMBER MERGE (from Deployment CDR):
            # Backfill phone only if existing record has missing/unknown phone and incoming payload has valid phone:
            if user_phone and user_phone not in ["unknown", "None", "null", "Valued Customer", ""]:
                if not rec.phone_number or rec.phone_number in ["unknown", "None", "null", "Valued Customer", ""]:
                    rec.phone_number = str(user_phone)
                    print(f"📞 [INBOUND CDR MERGE]: Backfilled phone number '{rec.phone_number}' on CallRecord #{rec.id} (interaction_id: {interaction_id})")

            # Protect previously locked Sarvam CDR user status from being overwritten by a later generic deployment CDR
            existing_locked_status = (
                rec.summary.get("sarvam_status")
                if isinstance(rec.summary, dict) and rec.summary.get("status_source") == "sarvam_cdr"
                else None
            )
            if sarvam_explicit_status:
                rec.status = sarvam_explicit_status
            elif existing_locked_status:
                rec.status = existing_locked_status
                output_vars["sarvam_status"] = existing_locked_status
                output_vars["status_source"] = "sarvam_cdr"
                output_vars["final_status"] = existing_locked_status
            else:
                rec.status = final_status
            rec.duration_seconds = duration if duration > 0 else rec.duration_seconds
            if st_dt:
                rec.start_time = st_dt
            elif call_start_time:
                ts_val = _parse_ts_flexible(call_start_time)
                if ts_val:
                    rec.start_time = ts_val
            if candidate_name and candidate_name.strip().lower() not in ["candidate", "customer", "valued customer", "none", "null", ""]:
                if not rec.candidate_name or rec.candidate_name.lower() in ["candidate", "customer", "valued customer", "none", "null", ""] or rec.candidate_name.startswith("Candidate #"):
                    rec.candidate_name = candidate_name
            if language_val:
                rec.language = language_val
            # ✅ PROTECT CUSTOM CDR SUMMARY: Never overwrite rich summary with empty deployment summary
            if isinstance(output_vars, dict) and output_vars:
                if isinstance(rec.summary, dict) and rec.summary:
                    merged_sum = dict(rec.summary)
                    merged_sum.update(output_vars)
                    rec.summary = merged_sum
                else:
                    rec.summary = output_vars
            # ✅ PROTECT CUSTOM CDR TRANSCRIPT: Never overwrite rich transcript with empty/short deployment transcript
            if transcript and len(str(transcript).strip()) > 5:
                if not rec.transcript or len(str(transcript).strip()) >= len(str(rec.transcript).strip()):
                    rec.transcript = transcript
            if recording_url:
                rec.audio_url = recording_url

            # Ensure call_type consistency for outbound calls
            url_call_type = request.GET.get("call_type")
            is_tata_inbound = (rec.call_type == "Inbound Call") or (rec.attempt_id and str(rec.attempt_id).startswith("tata_"))
            if not is_tata_inbound and (url_call_type == "outbound" or attempt_id or raw_data.get("direction") == "outbound" or call_obj.get("direction") == "outbound") and rec.call_type != "Outbound Call":
                rec.call_type = "Outbound Call"

            # Backfill sarvam_agent if missing
            if webhook_sarvam_agent and not rec.sarvam_agent:
                rec.sarvam_agent = webhook_sarvam_agent
            rec.save()
            print(f"✅ [SARVAM CDR LOGS]: Updated local SarvamCallRecord ID #{rec.id} for {rec.phone_number} ({rec.candidate_name}) -> Status: {final_status}, Duration: {rec.duration_seconds}s (Billed: {rec.billed_seconds}s), Recording: {'YES' if rec.audio_url else 'NO'}, Transcript: {'YES' if rec.transcript else 'NO'}, Agent: {rec.sarvam_agent.name if rec.sarvam_agent else 'N/A'}")
        else:
            if not user_phone and not interaction_id and not (candidate_name and candidate_name.strip().lower() not in ["customer", "candidate", "valued customer", "none", "null", ""]):
                print(f"⚠️ [SARVAM CDR LOGS]: Ignored dummy webhook payload (No user_phone, interaction_id, or candidate_name).")
            else:
                # ✅ ACCURATE CALL TYPE DETECTION:
                # 1. If campaign_id is present -> Outbound Call
                # 2. If call_type=outbound in callback URL -> Outbound Call
                # 3. If attempt_id is present -> Outbound Call
                # 4. If payload direction == 'outbound' -> Outbound Call
                # Otherwise -> Inbound Call
                url_call_type = request.GET.get("call_type")
                is_outbound = (
                    bool(request.GET.get("campaign_id") or raw_data.get("campaign_id"))
                    or url_call_type == "outbound"
                    or raw_data.get("direction") == "outbound"
                    or call_obj.get("direction") == "outbound"
                    or bool(attempt_id)
                )
                rec_call_type = "Outbound Call" if is_outbound else "Inbound Call"
                parsed_st = st_dt or _parse_ts_flexible(call_start_time)
                rec = SarvamCallRecord.objects.create(
                    sarvam_agent=webhook_sarvam_agent,
                    attempt_id=clean_attempt_id,
                    interaction_id=interaction_id,
                    phone_number=str(user_phone or "unknown"),
                    candidate_name=candidate_name or "Valued Customer",
                    language=language_val or "hi-IN",      # ✅ FIX: never pass None to NOT NULL column
                    status=final_status or "COMPLETED",
                    call_type=rec_call_type,
                    duration_seconds=duration or 0.0,
                    start_time=parsed_st,
                    summary=output_vars if isinstance(output_vars, dict) else {},
                    transcript=transcript or "",
                    audio_url=recording_url,
                )
        # Link campaign_id from query params or payload if not attached yet
        url_campaign_id = (
            request.GET.get("campaign_id")
            or raw_data.get("campaign_id")
            or (raw_data.get("agent_variables") or {}).get("campaign_id")
            or (raw_data.get("user_config") or {}).get("campaign_id")
            or (output_vars.get("campaign_id") if isinstance(output_vars, dict) else None)
            or (metadata.get("campaign_id") if isinstance(metadata, dict) else None)
        )
        if url_campaign_id and rec and not rec.campaign_id:
            try:
                from conversations.models import SarvamCampaign
                c_obj = SarvamCampaign.objects.filter(id=int(url_campaign_id)).first()
                if c_obj:
                    rec.campaign = c_obj
                    if not rec.created_by and c_obj.created_by:
                        rec.created_by = c_obj.created_by
                    rec.save(update_fields=["campaign", "created_by"])
                    print(f"🔗 [CAMPAIGN WEBHOOK MATCH]: Linked call #{rec.id} to Campaign #{c_obj.id}")
            except Exception as e:
                print(f"⚠️ [CAMPAIGN WEBHOOK MATCH ERROR]: {e}")

        # ✅ REAL-TIME CAMPAIGN LEAD SYNC: If this call belongs to a multi-stage campaign, update the lead outcome instantly!
        if rec:
            try:
                from conversations.models import SarvamCampaignLead
                CDR_MISSED_STATUSES = {
                    "NO_ANSWER", "BUSY", "FAILED", "UNREACHABLE", "CANCELLED", "MISSED",
                    "QUEUED", "DIALING", "UNANSWERED", "REJECTED", "NOT_ANSWERED", "TIMEOUT", "IN_PROGRESS", "PENDING"
                }
                c_lead = (
                    getattr(rec, "stage_1_lead", None).first()
                    or getattr(rec, "stage_2_lead", None).first()
                    or getattr(rec, "stage_3_lead", None).first()
                )
                if not c_lead and rec.campaign:
                    clean_p = "".join(filter(str.isdigit, str(rec.phone_number)))[-10:]
                    c_lead = rec.campaign.leads.filter(phone_number__icontains=clean_p).first()
                if not c_lead and rec.candidate_name and rec.candidate_name.strip().lower() not in ["customer", "candidate", "valued customer", "none", "null", ""]:
                    c_lead = SarvamCampaignLead.objects.filter(candidate_name__iexact=rec.candidate_name.strip()).order_by("-id").first()

                if c_lead:
                    stage_num = rec.campaign_stage or (
                        1 if (c_lead.stage_1_call_id == rec.id or not c_lead.stage_2_call_id) else (
                            2 if c_lead.stage_2_call_id == rec.id else 3
                        )
                    )
                    has_tx = bool(rec.transcript and len(str(rec.transcript).strip()) > 10)
                    has_real_sum = False
                    if isinstance(rec.summary, dict):
                        if rec.summary.get("call_summary") or str(rec.summary.get("final_status") or "").upper() in {"ANSWERED", "COMPLETED", "INTERESTED", "HIGH_INTENT", "NOT_INTERESTED", "CALLBACK", "GENERAL_INQUIRY", "MISMATCH"}:
                            has_real_sum = True

                    has_tx = bool(rec.transcript and len(str(rec.transcript).strip()) > 2)
                    has_tags = isinstance(rec.summary, dict) and bool(rec.summary.get("tags"))
                    is_ans = (
                        has_real_sum
                        or has_tags
                        or (rec.duration_seconds >= 2.0 and str(rec.status).upper() not in CDR_MISSED_STATUSES)
                        or (str(rec.status).upper() in {"ANSWERED", "COMPLETED", "INTERESTED", "HIGH_INTENT", "NOT_INTERESTED", "CALLBACK", "GENERAL_INQUIRY", "MISMATCH"} and rec.duration_seconds > 0)
                        or (has_tx and str(rec.status).upper() not in CDR_MISSED_STATUSES)
                    )

                    if stage_num == 1:
                        c_lead.stage_1_call = rec
                        if is_ans:
                            c_lead.stage_1_status = "ANSWERED"
                            c_lead.stage_2_status = "SKIPPED"
                            c_lead.stage_3_status = "SKIPPED"
                            c_lead.final_status = "ANSWERED"
                            print(f"🎯 [SARVAM CAMPAIGN SYNC]: Lead #{c_lead.id} ({c_lead.candidate_name}) marked ANSWERED ({rec.duration_seconds:.1f}s) in Stage 1 via Webhook.")
                        elif c_lead.stage_1_status != "ANSWERED" and c_lead.final_status != "ANSWERED":
                            c_lead.stage_1_status = "MISSED"
                            c_lead.final_status = "IN_PROGRESS"
                        c_lead.save()

                    elif stage_num == 2:
                        c_lead.stage_2_call = rec
                        if is_ans:
                            c_lead.stage_2_status = "ANSWERED"
                            c_lead.stage_3_status = "SKIPPED"
                            c_lead.final_status = "ANSWERED"
                            print(f"🎯 [SARVAM CAMPAIGN SYNC]: Lead #{c_lead.id} ({c_lead.candidate_name}) marked ANSWERED ({rec.duration_seconds:.1f}s) in Stage 2 (Retry 1) via Webhook.")
                        elif c_lead.stage_2_status != "ANSWERED" and c_lead.final_status != "ANSWERED":
                            c_lead.stage_2_status = "MISSED"
                            c_lead.final_status = "IN_PROGRESS"
                        c_lead.save()

                    elif stage_num == 3:
                        c_lead.stage_3_call = rec
                        if is_ans:
                            c_lead.stage_3_status = "ANSWERED"
                            c_lead.final_status = "ANSWERED"
                            print(f"🎯 [SARVAM CAMPAIGN SYNC]: Lead #{c_lead.id} ({c_lead.candidate_name}) marked ANSWERED ({rec.duration_seconds:.1f}s) in Stage 3 (Final Retry) via Webhook.")
                        elif c_lead.stage_3_status != "ANSWERED" and c_lead.final_status != "ANSWERED":
                            c_lead.stage_3_status = "MISSED"
                            c_lead.final_status = "MISSED_ALL_RETRIES"
                        c_lead.save()

                    # Recalculate and update campaign totals
                    camp = c_lead.campaign
                    if camp:
                        camp.stage_1_answered = camp.leads.filter(stage_1_status="ANSWERED").count()
                        camp.stage_1_missed = camp.leads.filter(stage_1_status="MISSED").count()
                        camp.stage_2_answered = camp.leads.filter(stage_2_status="ANSWERED").count()
                        camp.stage_2_missed = camp.leads.filter(stage_2_status="MISSED").count()
                        camp.stage_3_answered = camp.leads.filter(stage_3_status="ANSWERED").count()
                        camp.stage_3_missed = camp.leads.filter(stage_3_status="MISSED").count()
                        camp.answered_count = camp.leads.filter(final_status="ANSWERED").count()
                        camp.missed_count = camp.leads.filter(final_status="MISSED_ALL_RETRIES").count()
                        camp.save()
            except Exception as sync_err:
                print(f"⚠️ [SARVAM CAMPAIGN LEAD SYNC ERROR]: {sync_err}")

        # =========================================================
        # ✅ SARVAM IVR FORWARDING BRIDGE CORRELATION (SAFE HOOK)
        # =========================================================
        try:
            if rec and rec.sarvam_agent:
                from sarvam_ivr_bridge.engine import try_resolve_ivr_forwarded_caller
                try_resolve_ivr_forwarded_caller(rec)
        except Exception as e_ivr_hook:
            print(f"⚠️ [SARVAM IVR CORRELATION HOOK ERROR]: {e_ivr_hook}")

        # =========================================================
        # ✅ KYLAS CRM DISPATCH (ONLY for Third-Party Webhook Calls)
        # =========================================================
        try:
            if rec:
                crm_lead_id = None
                if isinstance(rec.summary, dict):
                    crm_lead_id = (
                        rec.summary.get("crm_lead_id")
                        or (rec.summary.get("received_payload") or {}).get("entity", {}).get("id")
                        or (rec.summary.get("received_payload") or {}).get("id")
                        or (rec.summary.get("received_payload") or {}).get("lead_id")
                    )

                is_webhook_call = "Webhook" in str(rec.call_type or "") or bool(crm_lead_id)

                if is_webhook_call and crm_lead_id:
                    print(f"📡 [THIRD-PARTY CDR PUSH] Pushing call log to Kylas CRM for Lead #{crm_lead_id}...")
                    from conversations.services.kylas_sarvam_bridge import KylasService
                    rec_start = rec.start_time
                    kylas_res = KylasService.log_call_activity(
                        lead_id=crm_lead_id,
                        phone_number=rec.phone_number,
                        cdr_data=raw_data,
                        recording_url=recording_url,
                        duration_seconds=rec.duration_seconds,
                        start_time=rec_start
                    )
                    print(f"📡 [THIRD-PARTY CDR PUSH RESULT]: {kylas_res}")
                    if isinstance(rec.summary, dict):
                        rec.summary["kylas_sync"] = kylas_res
                        rec.save(update_fields=["summary"])

                    # ✅ AUTOMATIC KYLAS LEAD TEMPERATURE UPDATE (HOT / WARM / COLD)
                    lead_temp = (
                        raw_data.get("lead_temperature")
                        or (raw_data.get("analytics") or {}).get("lead_temperature")
                        or (rec.summary.get("lead_temperature") if isinstance(rec.summary, dict) else None)
                    )
                    if not lead_temp:
                        import re
                        full_sum = str(raw_data.get("call_summary") or (rec.summary.get("call_summary") if isinstance(rec.summary, dict) else "") or "")
                        m = re.search(r'temperature:\s*([a-zA-Z]+)', full_sum, re.IGNORECASE)
                        if m:
                            lead_temp = m.group(1)

                    temp_res = kylas_res.get("temperature_sync") if isinstance(kylas_res, dict) else None
                    if lead_temp and not temp_res:
                        print(f"🌡️ [KYLAS CRM] Updating Lead #{crm_lead_id} Temperature to '{lead_temp}'...")
                        temp_res = KylasService.update_lead_temperature(lead_id=crm_lead_id, temperature=lead_temp)
                        print(f"🌡️ [KYLAS CRM] Temperature update result: {temp_res}")
                    if temp_res and isinstance(rec.summary, dict):
                        rec.summary["kylas_temperature_sync"] = temp_res
                        rec.save(update_fields=["summary"])

                    # ✅ UPDATE KYLAS WEBHOOK LEAD AUDIT WITH FULL CDR & KYLAS PUSH PROOF
                    try:
                        from conversations.models import KylasWebhookLeadAudit
                        from django.utils import timezone as _tz
                        audit_obj = KylasWebhookLeadAudit.objects.filter(call_record=rec).order_by("-received_at").first()
                        if not audit_obj and isinstance(rec.summary, dict) and rec.summary.get("kylas_audit_id"):
                            audit_obj = KylasWebhookLeadAudit.objects.filter(id=rec.summary["kylas_audit_id"]).first()
                        if not audit_obj and rec.attempt_id:
                            audit_obj = KylasWebhookLeadAudit.objects.filter(sarvam_attempt_id=rec.attempt_id).order_by("-received_at").first()
                        if not audit_obj and crm_lead_id:
                            audit_obj = KylasWebhookLeadAudit.objects.filter(
                                crm_lead_id=str(crm_lead_id),
                                trigger_status="TRIGGERED",
                            ).order_by("-received_at").first()

                        if audit_obj:
                            dur_val = float(rec.duration_seconds or 0.0)
                            raw_out = str(
                                raw_data.get("call_outcome")
                                or raw_data.get("call_disposition")
                                or raw_data.get("status")
                                or rec.status
                                or ""
                            ).lower()
                            if dur_val > 0:
                                outcome_bucket = "CONNECTED"
                            elif "busy" in raw_out:
                                outcome_bucket = "BUSY"
                            elif "reject" in raw_out or "decline" in raw_out:
                                outcome_bucket = "REJECTED"
                            elif "fail" in raw_out or "error" in raw_out or "invalid" in raw_out:
                                outcome_bucket = "FAILED"
                            else:
                                outcome_bucket = "NO_ANSWER"

                            audit_obj.call_record = rec
                            audit_obj.cdr_received = True
                            audit_obj.cdr_received_at = _tz.now()
                            audit_obj.interaction_id = str(rec.interaction_id or interaction_id or audit_obj.interaction_id or "")[:200]
                            audit_obj.call_duration_seconds = dur_val
                            audit_obj.call_outcome_status = outcome_bucket
                            if lead_temp:
                                audit_obj.lead_temperature = str(lead_temp)[:50]
                            if raw_data.get("call_summary"):
                                audit_obj.call_summary = str(raw_data.get("call_summary"))
                            if rec.audio_url or recording_url:
                                audit_obj.recording_url = str(rec.audio_url or recording_url)

                            if isinstance(kylas_res, dict) and kylas_res.get("status") == "success":
                                audit_obj.kylas_push_status = "SUCCESS"
                                k_data = kylas_res.get("data") or {}
                                if isinstance(k_data, dict) and k_data.get("id"):
                                    audit_obj.kylas_call_log_id = str(k_data.get("id"))
                                audit_obj.kylas_push_error = ""
                            else:
                                audit_obj.kylas_push_status = "ERROR"
                                audit_obj.kylas_push_error = str(
                                    (kylas_res or {}).get("hint")
                                    or (kylas_res or {}).get("response")
                                    or (kylas_res or {}).get("message")
                                    or kylas_res
                                )[:1000]

                            if isinstance(temp_res, dict):
                                if temp_res.get("status") == "success":
                                    audit_obj.kylas_temp_sync_status = f"SUCCESS ({temp_res.get('temperature', lead_temp)})"
                                else:
                                    audit_obj.kylas_temp_sync_status = f"{str(temp_res.get('status') or 'ERROR').upper()}: {str(temp_res.get('message') or temp_res.get('code') or '')[:60]}"
                            audit_obj.save()
                            print(f"🧾 [KYLAS AUDIT UPDATED]: Audit #{audit_obj.id} -> Outcome={outcome_bucket}, Duration={dur_val}s, KylasPush={audit_obj.kylas_push_status}")
                    except Exception as audit_err:
                        print(f"⚠️ [KYLAS AUDIT UPDATE ERROR]: {audit_err}")
                else:
                    print(f"ℹ️ [KYLAS CRM SKIPPED]: Call #{rec.id} is an internal/dashboard call (call_type: {rec.call_type}). Skipping third-party push.")
                    # Still sync audit record if one exists without a crm_lead_id (e.g. generic third-party webhook)
                    try:
                        from conversations.models import KylasWebhookLeadAudit
                        from django.utils import timezone as _tz
                        audit_obj = KylasWebhookLeadAudit.objects.filter(call_record=rec).order_by("-received_at").first()
                        if audit_obj:
                            dur_val = float(rec.duration_seconds or 0.0)
                            audit_obj.cdr_received = True
                            audit_obj.cdr_received_at = _tz.now()
                            audit_obj.interaction_id = str(rec.interaction_id or interaction_id or "")[:200]
                            audit_obj.call_duration_seconds = dur_val
                            audit_obj.call_outcome_status = "CONNECTED" if dur_val > 0 else "NO_ANSWER"
                            audit_obj.kylas_push_status = "SKIPPED"
                            audit_obj.kylas_push_error = "No crm_lead_id on webhook payload"
                            if raw_data.get("call_summary"):
                                audit_obj.call_summary = str(raw_data.get("call_summary"))
                            if rec.audio_url or recording_url:
                                audit_obj.recording_url = str(rec.audio_url or recording_url)
                            audit_obj.save()
                    except Exception:
                        pass
        except Exception as k_err:
            print(f"⚠️ [KYLAS CRM DISPATCH ERROR]: {k_err}")

        # ✅ POST-CALL AI CONVERSATION SUMMARY & ACCURATE TAG ALLOCATION
        if rec and (rec.transcript or (isinstance(rec.summary, dict) and rec.summary.get("conversation_log")) or rec.duration_seconds > 0):
            try:
                from conversations.services.call_summarizer import process_and_save_call_record_summary
                process_and_save_call_record_summary(rec.id, async_mode=True)
            except Exception as sum_err:
                print(f"⚠️ [SARVAM CDR SUMMARY TRIGGER ERROR]: {sum_err}")

        # ✅ AUTO RECORDING RETRY: If no recording yet, spawn background thread to retry
        # Sarvam takes 30-90 seconds to process audio after call ends
        if rec and not rec.audio_url and rec.interaction_id and "/" in rec.interaction_id:
            import threading
            record_id = rec.id
            iid = rec.interaction_id

            def _retry_fetch_recording(record_id, interaction_id, max_retries=4, delay_sec=60):
                """Background thread: retries fetching recording every 60s until available."""
                import time
                import requests as _requests
                import os
                from django.db import close_old_connections

                close_old_connections()
                # ✅ Use this record's agent credentials (not hardcoded Raahi env values)
                try:
                    from conversations.models import SarvamCallRecord as _SCR, SarvamAgent as _SA
                    _r = _SCR.objects.select_related("sarvam_agent").filter(id=record_id).first()
                    _agent = _r.sarvam_agent if (_r and _r.sarvam_agent) else None
                except Exception:
                    _agent = None

                if _agent and _agent.org_id and _agent.api_key:
                    org_id = _agent.org_id
                    ws_id = _agent.workspace_id
                    app_id = _agent.app_id
                    api_key = _agent.api_key
                else:
                    org_id = os.getenv("SARVAM_ORG_ID", "01a03cbf-1bf4-70f0-995f-854d6d2dd105")
                    ws_id = os.getenv("SARVAM_WORKSPACE_ID", "01a03cbf-1bfb-770a-bb91-06baeec9d28e")
                    app_id = os.getenv("SARVAM_AGENT_ID", "iiiEM---Rec-136dc7be-adb6")
                    api_key = os.getenv("SARVAM_AGENT_API_KEY", "")

                rec_url = f"https://apps.sarvam.ai/api/analytics/v1/{org_id}/{ws_id}/{app_id}/recordings/{interaction_id}"
                headers = {"X-API-Key": api_key}

                try:
                    for attempt in range(1, max_retries + 1):
                        time.sleep(delay_sec)
                        try:
                            close_old_connections()
                            # Import inside thread after sleep — Django is already set up by Daphne
                            from conversations.models import SarvamCallRecord
                            r = SarvamCallRecord.objects.filter(id=record_id).first()
                            if not r:
                                break
                            if r.audio_url:
                                print(f"✅ [RECORDING RETRY] Record #{record_id} already has audio, skipping.")
                                break

                            print(f"🔄 [RECORDING RETRY] Attempt {attempt}/{max_retries} for {interaction_id}...")
                            resp = _requests.get(rec_url, headers=headers, timeout=15, allow_redirects=True)

                            if resp.status_code == 200:
                                # Got the audio — save the URL
                                final_url = resp.url
                                r.audio_url = final_url
                                r.save(update_fields=["audio_url"])
                                try:
                                    from shreyas_portal.models import ShreyasCallLead
                                    from django.db.models import Q
                                    ShreyasCallLead.objects.filter(
                                        Q(sarvam_call_record=r) | Q(interaction_id=r.interaction_id)
                                    ).update(audio_url=final_url)
                                except Exception:
                                    pass
                                try:
                                    from conversations.models import KylasWebhookLeadAudit
                                    KylasWebhookLeadAudit.objects.filter(call_record=r).update(recording_url=final_url)
                                except Exception:
                                    pass
                                print(f"✅ [RECORDING RETRY] Got recording for record #{record_id} on attempt {attempt}! Saved: {final_url[:80]}")

                                # If transcript was missing, also trigger AI summary
                                if not r.summary or not r.summary.get("call_summary"):
                                    try:
                                        from conversations.services.call_summarizer import process_and_save_call_record_summary
                                        process_and_save_call_record_summary(r.id, async_mode=True)
                                    except Exception:
                                        pass
                                break
                            elif resp.status_code == 404:
                                print(f"⏳ [RECORDING RETRY] Not ready yet (attempt {attempt}/{max_retries}), retrying in {delay_sec}s...")
                            else:
                                print(f"⚠️ [RECORDING RETRY] Unexpected status {resp.status_code} on attempt {attempt}")
                        except Exception as e:
                            print(f"⚠️ [RECORDING RETRY] Attempt {attempt} error: {e}")
                finally:
                    close_old_connections()

            t = threading.Thread(target=_retry_fetch_recording, args=(record_id, iid), daemon=True)
            t.start()
            print(f"⏳ [RECORDING RETRY] Scheduled background retry for record #{rec.id} (interaction: {iid})")

        # ── SAFE TRIGGER: WHATSAPP AUTOMATION (Per-Agent Multi-Tenant) ──
        if rec:
            try:
                from whatsapp_automation.services.dispatcher import trigger_whatsapp_for_call
                trigger_whatsapp_for_call(rec, async_mode=True)
            except Exception as _wa_err:
                print(f"⚠️ [WHATSAPP HOOK FROM CDR NOTICE]: {_wa_err}")

        # ── SAFE TRIGGER: PER-AGENT RESUME PDF BUILDER ──
        if rec:
            try:
                from resume_builder.services.pipeline import process_resume_for_call
                process_resume_for_call(rec, async_mode=True, cdr_payload=raw_data)
            except Exception as _res_err:
                print(f"⚠️ [RESUME BUILDER HOOK NOTICE]: {_res_err}")

        # ── SAFE AUTO-ROUTING TO SHREYAS FOUNDATION PORTAL ──
        if rec and rec.sarvam_agent and ("shreyas" in (rec.sarvam_agent.slug or "").lower() or "shreyas" in (rec.sarvam_agent.name or "").lower() or "shreyas" in (rec.sarvam_agent.app_id or "").lower()):
            try:
                from shreyas_portal.classifier import route_and_save_shreyas_lead
                c_name = rec.candidate_name
                agent_vars = dict(fav)
                agent_vars.update(oav)
                explicit_int = ""
                if isinstance(agent_vars, dict):
                    u_cand = agent_vars.get("user_name") or agent_vars.get("caller_name")
                    if u_cand and str(u_cand).strip().lower() not in ["customer", "valued customer", "none", "null", ""]:
                        c_name = str(u_cand).strip()
                    explicit_int = agent_vars.get("interest_field") or agent_vars.get("interest_sub_field") or ""

                route_and_save_shreyas_lead(
                    phone_number=rec.phone_number,
                    caller_name=c_name,
                    transcript=rec.transcript or "",
                    summary=rec.summary.get("call_summary") if isinstance(rec.summary, dict) else str(rec.summary or ""),
                    audio_url=rec.audio_url or "",
                    duration_seconds=rec.duration_seconds or 0.0,
                    status=rec.status or "COMPLETED",
                    interaction_id=rec.interaction_id or "",
                    sarvam_call_record=rec,
                    call_type=rec.call_type or "Inbound Call",
                    explicit_interest=explicit_int
                )
            except Exception as _sh_err:
                print(f"⚠️ [SHREYAS HOOK FROM CDR NOTICE]: {_sh_err}")

        return Response({
            "status": "success",
            "message": "Sarvam AI CDR webhook data & audio recording synced successfully",
            "record_id": rec.id if rec else None,
            "interaction_id": rec.interaction_id if rec else None,
            "status_saved": rec.status if rec else final_status,
            "audio_url": rec.audio_url if rec else None
        }, status=200)

    except Exception as e:
        print(f"❌ [SARVAM CDR WEBHOOK ERROR]: {e}")
        return Response({"status": "error", "message": str(e)}, status=500)



def safe_int_val(val, default=0):
    if not val:
        return default
    try:
        return int(float(str(val)))
    except Exception:
        return default

def is_bot_did(num_str):
    if not num_str:
        return True
    num_s = str(num_str).strip()
    if num_s.lower() in ["unknown", "none", "not provided", ""]:
        return True
    digits = "".join(filter(str.isdigit, num_s))
    if not digits or len(digits) < 7:
        return True
    clean = digits[2:] if (len(digits) == 12 and digits.startswith("91")) else digits
    
    known_did_exact = [
        "7971019136", "917971019136",
        "9429390434", "919429390434",
        "7971019486", "917971019486",
        "7971017251", "917971017251",
        "7971019270", "917971019270",
        "7969016753", "917969016753",
        "9484959435", "919484959435",
        "8758007011", "918758007011",
        "100259134222", "91100259134222",
    ]
    if any(kd in digits for kd in known_did_exact):
        return True
    
    did_prefixes = ("797101", "796901", "942939", "948495", "875800", "100259")
    if clean.startswith(did_prefixes) or digits.startswith(did_prefixes):
        return True
        
    return False


def _process_telecom_cdr_request(request, raw_data, target_agent_id=None):
    """
    Internal helper to process CDR webhook data from Service 1 or Service 2.
    """

    # Normalize Service 2 format to internal schema format
    if "call" in raw_data:
        call_data = raw_data["call"]
        event = raw_data.get("event", "")

        # Accept final call events (completed, failed, ended, or if no event string provided)
        is_final = not event or event in ["call.completed", "call.failed", "call.ended"]
        if not is_final:
            return Response(
                {"status": "ignored", "message": f"Non-final event '{event}' ignored"},
                status=200
            )

        # Map Service 2 fields to old format keys
        custom_params = call_data.get("customParameters") or call_data.get("custom_parameters")
        if not isinstance(custom_params, dict):
            custom_params = {}
            
        payload_call_type = (custom_params.get("callType") or custom_params.get("call_type") or "").lower()
        direction_val = str(call_data.get("direction") or "").lower()
        
        if direction_val == "inbound" or payload_call_type == "inbound":
            direction = "inbound"
        else:
            direction = "outbound"

        # First priority: Direct phone_number field if present (Insurance-Bot / IVRManager format)
        direct_phone = raw_data.get("phone_number") or raw_data.get("caller_number")
        raw_did = raw_data.get("did") or call_data.get("from") or call_data.get("to") or ""

        if direct_phone and not is_bot_did(direct_phone):
            phone_number = str(direct_phone).strip()
            did = str(raw_did if is_bot_did(raw_did) else "unknown").strip()
        elif raw_did and not is_bot_did(raw_did):
            phone_number = str(raw_did).strip()
            did = str(direct_phone if is_bot_did(direct_phone) else "unknown").strip()
        else:
            raw_from = str(call_data.get("from") or "").strip()
            raw_to = str(call_data.get("to") or "").strip()

            if not is_bot_did(raw_from):
                phone_number = raw_from
                did = raw_to if is_bot_did(raw_to) else "unknown"
            elif not is_bot_did(raw_to):
                phone_number = raw_to
                did = raw_from if is_bot_did(raw_from) else "unknown"
            else:
                phone_number = "unknown"
                did = raw_from if is_bot_did(raw_from) else (raw_to if is_bot_did(raw_to) else "unknown")

        print(f"🎯 [CDR RESOLVED USER CALLER NUMBER]: {phone_number} (DID: {did})")

        status = call_data.get("status", "")
        if status in ["failed", "FAILED"]:
            disposition = "FAILED"
        elif call_data.get("callStatus") in ["NO ANSWER", "NO_ANSWER"]:
            disposition = "NO ANSWER"
        elif call_data.get("answeredAt") is not None or status in ["ended", "completed"]:
            disposition = "ANSWERED"
        else:
            disposition = "NO ANSWER"

        data = {
            "uniqueid": call_data.get("id") or raw_data.get("uniqueid") or f"cdr_{uuid.uuid4().hex[:12]}",
            "ws_session_id": call_data.get("id") or raw_data.get("ws_session_id"),
            "phone_number": phone_number or "unknown",
            "did": did or "unknown",
            "duration": safe_int_val(call_data.get("durationSec") or raw_data.get("duration")),
            "disposition": disposition,
            "call_type": direction.upper(),
            "recording_file_name": call_data.get("recordingUrl") or call_data.get("recording_file_name") or raw_data.get("recording_file_name") or raw_data.get("resource_url") or "",
            "call_id": safe_int_val(custom_params.get("outboundQueueId") or raw_data.get("call_id")),
        }

        # Parse and format dates to strings
        started_at_str = call_data.get("startedAt") or raw_data.get("calldate") or raw_data.get("callDate")
        if started_at_str:
            try:
                dt_obj = dt.strptime(started_at_str.split(".")[0].replace("Z", ""), "%Y-%m-%dT%H:%M:%S")
                data["calldate"] = dt_obj.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                data["calldate"] = started_at_str
        else:
            data["calldate"] = dt.now().strftime("%Y-%m-%d %H:%M:%S")

        answered_at_str = call_data.get("answeredAt") or raw_data.get("answer_time")
        if answered_at_str:
            try:
                dt_obj = dt.strptime(answered_at_str.split(".")[0].replace("Z", ""), "%Y-%m-%dT%H:%M:%S")
                data["answer_time"] = dt_obj.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                data["answer_time"] = answered_at_str
        else:
            data["answer_time"] = None
    else:
        # Service 1 / IVRManager format
        data = dict(raw_data)
        data["calldate"] = raw_data.get("calldate") or raw_data.get("callDate") or dt.now().strftime("%Y-%m-%d %H:%M:%S")
        data["recording_file_name"] = raw_data.get("recording_file_name") or raw_data.get("resource_url") or ""
        data["duration"] = safe_int_val(raw_data.get("duration") or raw_data.get("call_duration"))
        data["disposition"] = raw_data.get("disposition") or raw_data.get("call_status") or "ANSWERED"
        data["call_id"] = safe_int_val(raw_data.get("call_id"))

    # Ensure required fields have valid defaults
    if "call_id" not in data or data["call_id"] is None:
        data["call_id"] = 0
    if "phone_number" not in data or not data["phone_number"]:
        data["phone_number"] = "unknown"
    if "did" not in data or not data["did"]:
        data["did"] = "unknown"
    if "uniqueid" not in data or not data["uniqueid"]:
        data["uniqueid"] = f"cdr_{uuid.uuid4().hex[:12]}"
    if "calldate" not in data or not data["calldate"]:
        data["calldate"] = dt.now().strftime("%Y-%m-%d %H:%M:%S")

    print("\n" + "─" * 80)
    print("📋 [NORMALIZED ICEMAKE POST PAYLOAD - IVRManager Format]:")
    import json
    normalized_print_payload = {
        "call_id": data.get("call_id"),
        "phone_number": data.get("phone_number"),
        "did": data.get("did"),
        "uniqueid": data.get("uniqueid"),
        "call_date": data.get("calldate"),
        "call_status": data.get("disposition"),
        "call_duration": str(data.get("duration")),
        "resource_url": data.get("recording_file_name")
    }
    print(json.dumps(normalized_print_payload, indent=2, default=str))
    print("─" * 80 + "\n")

    # Parse dates safely
    from django.utils import timezone
    try:
        calldate = dt.strptime(data["calldate"], "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        calldate = timezone.now()

    if not calldate:
        calldate = timezone.now()

    answer_time = None
    if data.get("answer_time"):
        try:
            answer_time = dt.strptime(data["answer_time"], "%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            pass

    # Try to match to existing Conversation
    conversation = None
    matched = False

    # 1. BEST: Match by ws_session_id → Conversation.stream_sid (checking with and without "stream_" prefix)
    ws_sid = data.get("ws_session_id")
    if ws_sid:
        conversation = Conversation.objects.filter(stream_sid=ws_sid).first()
        if not conversation:
            # Try with "stream_" prefix
            conversation = Conversation.objects.filter(stream_sid=f"stream_{ws_sid}").first()
        if not conversation and ws_sid.startswith("stream_"):
            # Try without "stream_" prefix
            conversation = Conversation.objects.filter(stream_sid=ws_sid[7:]).first()

        if conversation:
            print(f"PERFECT MATCH: ws_session_id '{ws_sid}' -> Conversation {conversation.id}")

    # 2. FALLBACK: Match by phone number (last 10 digits) within 15 mins window
    if not conversation:
        raw_phone = data.get("phone_number", "")
        if raw_phone and calldate:
            import datetime
            clean_phone = "".join(filter(str.isdigit, raw_phone))[-10:]
            if clean_phone:
                time_15m_start = calldate - datetime.timedelta(minutes=15)
                time_15m_end = calldate + datetime.timedelta(minutes=15)
                qs = Conversation.objects.filter(
                    user_number__icontains=clean_phone,
                    cdr__isnull=True,
                    started_at__range=(time_15m_start, time_15m_end)
                )
                if target_agent_id:
                    qs = qs.filter(agent_id=target_agent_id)
                conversation = qs.order_by("-started_at").first()
                if conversation:
                    print(f"FALLBACK MATCH: Phone '{clean_phone}' -> Conversation {conversation.id}")

    # 3. SECOND FALLBACK: Match by timestamp window (for Service 2 "unknown" phone numbers) - only match conversations without a CDR
    if not conversation:
        raw_phone = data.get("phone_number", "")
        if raw_phone and calldate:
            import datetime
            time_threshold_start = calldate - datetime.timedelta(minutes=5)
            time_threshold_end = calldate + datetime.timedelta(minutes=5)
            
            qs = Conversation.objects.filter(
                user_number="unknown",
                cdr__isnull=True,
                started_at__range=(time_threshold_start, time_threshold_end)
            )
            if target_agent_id:
                qs = qs.filter(agent_id=target_agent_id)
            conversation = qs.order_by("-started_at").first()
            
            if conversation:
                print(f"CDR TIMESTAMP MATCH: Linked unmatched 'unknown' Conversation {conversation.id} to phone {raw_phone}")

    # 4. THIRD FALLBACK: Match latest active conversation created around calldate (within 15 mins)
    if not conversation and calldate:
        import datetime
        time_start = calldate - datetime.timedelta(minutes=15)
        time_end = calldate + datetime.timedelta(minutes=15)
        qs = Conversation.objects.filter(
            started_at__range=(time_start, time_end)
        )
        if target_agent_id:
            qs = qs.filter(agent_id=target_agent_id)
        conversation = qs.order_by("-started_at").first()

    if conversation:
        matched = True
        new_call_type = data.get("call_type")
        if new_call_type and conversation.call_type != new_call_type:
            conversation.call_type = new_call_type
            conversation.save(update_fields=["call_type"])

        if data.get("phone_number") and data.get("phone_number") != "unknown" and not is_bot_did(data.get("phone_number")):
            conversation.user_number = data.get("phone_number", "")
            conversation.save(update_fields=["user_number"])

    # Handle Recording (Download from provider and upload to Azure)
    rec_file = data.get("recording_file_name", "")
    if rec_file:
        if not rec_file.startswith("http"):
            original_url = f"https://voice-bot.on-forge.com/recordings/{rec_file}"
        else:
            original_url = rec_file
        
        azure_service = AzureBlobService()
        azure_url = azure_service.download_and_upload(original_url, data.get("phone_number", "unknown"))
        
        if azure_url:
            rec_file = azure_url
        else:
            rec_file = original_url

    # Save or update CDR safely
    existing_cdr = None
    if conversation:
        existing_cdr = CallDetailRecord.objects.filter(conversation=conversation).first()
    if not existing_cdr and data.get("uniqueid"):
        existing_cdr = CallDetailRecord.objects.filter(uniqueid=data["uniqueid"]).first()

    if existing_cdr:
        if data.get("phone_number") and data.get("phone_number") != "unknown" and not is_bot_did(data.get("phone_number")):
            existing_cdr.phone_number = data.get("phone_number")
        if data.get("did") and data.get("did") != "unknown" and is_bot_did(data.get("did")):
            existing_cdr.did = data.get("did")
        existing_cdr.recording_file_name = rec_file or existing_cdr.recording_file_name
        existing_cdr.duration = safe_int_val(data.get("duration"), existing_cdr.duration)
        existing_cdr.disposition = data.get("disposition", existing_cdr.disposition)
        existing_cdr.answer_time = answer_time or existing_cdr.answer_time
        if not existing_cdr.uniqueid or existing_cdr.uniqueid == str(data["uniqueid"]):
            existing_cdr.uniqueid = data["uniqueid"]
        existing_cdr.matched = True
        existing_cdr.save()
        cdr = existing_cdr
    else:
        try:
            with transaction.atomic():
                cdr = CallDetailRecord.objects.create(
                    conversation=conversation,
                    telecom_call_id=safe_int_val(data.get("call_id"), 0),
                    phone_number=data.get("phone_number", ""),
                    calldate=calldate,
                    did=data.get("did", ""),
                    duration=safe_int_val(data.get("duration"), 0),
                    disposition=data.get("disposition", "ANSWERED"),
                    call_type=data.get("call_type", "OUTBOUND"),
                    answer_time=answer_time,
                    uniqueid=data.get("uniqueid") or f"cdr_{uuid.uuid4().hex[:12]}",
                    recording_file_name=rec_file,
                    matched=matched,
                )
        except IntegrityError as e:
            existing_cdr = CallDetailRecord.objects.filter(uniqueid=data["uniqueid"]).first()
            if existing_cdr:
                if rec_file and not existing_cdr.recording_file_name:
                    existing_cdr.recording_file_name = rec_file
                    existing_cdr.save(update_fields=["recording_file_name"])
                return Response(
                    {"status": "duplicate", "message": "CDR already received for this uniqueid", "cdr_id": existing_cdr.id},
                    status=200
                )
            else:
                import uuid
                cdr = CallDetailRecord.objects.create(
                    conversation=conversation,
                    telecom_call_id=safe_int_val(data.get("call_id"), 0),
                    phone_number=data.get("phone_number", ""),
                    calldate=calldate,
                    did=data.get("did", ""),
                    duration=safe_int_val(data.get("duration"), 0),
                    disposition=data.get("disposition", "ANSWERED"),
                    call_type=data.get("call_type", "OUTBOUND"),
                    answer_time=answer_time,
                    uniqueid=f"cdr_{uuid.uuid4().hex[:12]}",
                    recording_file_name=rec_file,
                    matched=matched,
                )

    result = {
        "status": "success",
        "cdr_id": cdr.id,
        "matched": matched,
    }

    if matched and conversation:
        result["conversation_id"] = conversation.id
        result["agent_name"] = conversation.agent.name if conversation.agent else None

        # Check if Ice Make Ticket exists for this conversation and sync to Google Sheet
        try:
            from icemake_bot.models import IcemakeTicket
            ticket = IcemakeTicket.objects.filter(conversation=conversation).first()
            if ticket:
                is_v2 = (
                    (conversation.agent and "v2" in conversation.agent.name.lower()) or
                    (conversation.agent and conversation.agent.role_template and "v2" in conversation.agent.role_template.role_name.lower()) or
                    bool(ticket.machine_sr_no and ticket.machine_sr_no != "Not Provided")
                )
                if is_v2:
                    from icemake_v2_bot.strategy import _append_to_google_sheet
                else:
                    from icemake_bot.strategy import _append_to_google_sheet

                real_num = data.get("phone_number")
                if real_num and real_num != "unknown" and not is_bot_did(real_num):
                    force_sync = not ticket.google_sheet_synced or not ticket.calling_number or is_bot_did(ticket.calling_number)
                    if force_sync:
                        print(f"🎯 [ICEMAKE POST API CDR RECEIVED]: Processing real SIM caller number '{real_num}' for Ticket #{ticket.ticket_number} (is_v2={is_v2})")
                        _append_to_google_sheet(ticket, force=True)
                elif not ticket.google_sheet_synced:
                    _append_to_google_sheet(ticket, force=False)
        except Exception as e_resync:
            print(f"⚠️ Ice Make POST API Google Sheet sync error: {e_resync}")

    # 🔄 AUTO-DIALER: Trigger next call if a campaign is active
    try:
        from bot.models import CampaignStatus
        status = CampaignStatus.objects.filter(id=1).first()
        if status and status.is_active:
            from bot.views import on_call_ended
            on_call_ended(data.get("phone_number", ""))
    except Exception as e:
        print(f"⚠️ AUTO-DIALER trigger error: {e}")

    return Response(result, status=201)


@api_view(["GET"])
def telecom_cdr_list(request):
    """
    Returns all CDR records with optional filters.
    Query params: ?matched=true|false  &did=+91...  &disposition=ANSWERED
    """
    cdrs = CallDetailRecord.objects.select_related("conversation", "conversation__agent").order_by("-received_at")

    # Filters
    matched = request.GET.get("matched")
    if matched is not None:
        cdrs = cdrs.filter(matched=matched.lower() == "true")

    did = request.GET.get("did")
    if did:
        cdrs = cdrs.filter(did=did)

    disposition = request.GET.get("disposition")
    if disposition:
        cdrs = cdrs.filter(disposition=disposition)

    total = cdrs.count()
    matched_count = cdrs.filter(matched=True).count()
    unmatched_count = cdrs.filter(matched=False).count()

    records = []
    for cdr in cdrs[:200]:  # Limit to 200 records
        record = {
            "id": cdr.id,
            "telecom_call_id": cdr.telecom_call_id,
            "phone_number": cdr.phone_number,
            "calldate": cdr.calldate.isoformat() if cdr.calldate else None,
            "did": cdr.did,
            "duration": cdr.duration,
            "disposition": cdr.disposition,
            "call_type": cdr.call_type,
            "answer_time": cdr.answer_time.isoformat() if cdr.answer_time else None,
            "uniqueid": cdr.uniqueid,
            "recording_file_name": cdr.recording_file_name,
            "matched": cdr.matched,
            "received_at": cdr.received_at.isoformat(),
        }
        if cdr.matched and cdr.conversation:
            record["session_id"] = cdr.conversation.session_id
            record["agent_name"] = cdr.conversation.agent.name if cdr.conversation.agent else None
        records.append(record)

    return Response({
        "total": total,
        "matched": matched_count,
        "unmatched": unmatched_count,
        "records": records,
    })


# ======================================================
# CALL MINUTES USAGE API
# ======================================================
import math

def _round_seconds_to_billed_minutes(total_seconds):
    """
    Stepped minute billing logic (+1 min bonus when >30s):
      - 0 sec => 0 min
      - 1 to 30 sec => 1 min
      - 31 to 60 sec => 2 min
      - 61 to 90 sec => 2 min
      - 91 to 120 sec => 3 min
      - 121 to 150 sec => 3 min
      - 151 to 180 sec => 4 min
      etc.
    """
    if total_seconds <= 0:
        return 0.0
    dur = float(total_seconds)
    full_mins = int(dur // 60)
    rem_secs = dur % 60
    if rem_secs == 0:
        billed_mins = full_mins + 1 if full_mins > 0 else 0
    elif rem_secs <= 30:
        billed_mins = full_mins + 1
    else:  # rem_secs > 30
        billed_mins = full_mins + 2
    return float(billed_mins)


def _calculate_bot_usage(agent):
    """Calculate total billed minutes for a given VoiceAgent."""
    return agent.used_minutes


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def minutes_usage_api(request):
    """
    Returns call minutes usage vs quota.
    - Superadmin: returns usage for ALL bots
    - Subadmin/User: returns usage for their assigned bot only
    """
    user = request.user
    is_admin = user.is_superuser

    results = []

    if is_admin:
        # Superadmin sees all bots
        bots = VoiceAgent.objects.filter(is_active=True)
        for bot in bots:
            used = _calculate_bot_usage(bot)
            results.append({
                "bot_id": str(bot.id),
                "bot_name": bot.name,
                "used_minutes": used,
                "quota_minutes": bot.minutes_quota,
                "remaining_minutes": round(max(bot.minutes_quota - used, 0), 1),
            })
        # Also provide a combined total
        total_used = sum(r["used_minutes"] for r in results)
        total_quota = sum(r["quota_minutes"] for r in results)
        return Response({
            "is_admin": True,
            "total_used": round(total_used, 1),
            "total_quota": total_quota,
            "total_remaining": round(max(total_quota - total_used, 0), 1),
            "bots": results,
        })
    else:
        # Subadmin / normal user — show their assigned bot's usage
        assigned_agent = None
        if hasattr(user, 'profile') and user.profile.assigned_agent:
            assigned_agent = user.profile.assigned_agent

        if assigned_agent:
            used = _calculate_bot_usage(assigned_agent)
            return Response({
                "is_admin": False,
                "bot_id": str(assigned_agent.id),
                "bot_name": assigned_agent.name,
                "used_minutes": used,
                "quota_minutes": assigned_agent.minutes_quota,
                "remaining_minutes": round(max(assigned_agent.minutes_quota - used, 0), 1),
            })
        else:
            return Response({
                "is_admin": False,
                "used_minutes": 0,
                "quota_minutes": 0,
                "remaining_minutes": 0,
                "message": "No bot assigned to this user.",
            })

def icemake_dashboard_page(request):
    """Renders the ICEMAKE Support & Call Recordings Dashboard page."""
    from django.shortcuts import render
    return render(request, "icemake_dashboard.html")


def resolve_engineer_for_state(location_str):
    if not location_str:
        return "Mr Rutvik", "919727721447"
    loc_lower = str(location_str).lower().strip()
    
    try:
        from icemake_bot.strategy import STATE_ENGINEER_MAPPING
        for key, info in STATE_ENGINEER_MAPPING.items():
            if key in loc_lower:
                return info.get("name", "Mr Rutvik"), info.get("phone", "919727721447")
    except Exception:
        pass
        
    return "Mr Rutvik", "919727721447"


_ICEMAKE_WHATSAPP_CACHE = {
    "tickets": [],
    "updated_at": None
}


@api_view(["GET"])
def icemake_dashboard_data(request):
    """
    Returns JSON array of all IcemakeTicket records joined with CallDetailRecord,
    AND integrates live WhatsApp CRM inquiries from external API.
    Voice agent leads update automatically on auto-refresh, while WhatsApp leads
    only hit the external API on manual refresh or initial load.
    """
    global _ICEMAKE_WHATSAPP_CACHE
    from datetime import timedelta
    from django.db.models import Q
    from icemake_bot.models import IcemakeTicket
    from conversations.models import CallDetailRecord
    import requests as _requests

    # Filter strictly for Ice Make V1 Voice Agent tickets (strictly isolate from V2)
    tickets = IcemakeTicket.objects.filter(
        ~Q(conversation__agent__name__icontains="V2") &
        ~Q(conversation__agent__role_template__role_name__icontains="V2") &
        (Q(conversation__agent__name__iexact="Ice Make Support Agent") | Q(conversation__agent__role_template__role_name__iexact="Ice Make Cold Room Support"))
    ).select_related("conversation").order_by("-created_at")
    
    data = []
    for t in tickets:
        cdr = None
        # 1. Direct match on conversation CDR
        if t.conversation:
            cdr = CallDetailRecord.objects.filter(conversation=t.conversation).exclude(recording_file_name="").first()
            if not cdr:
                cdr = CallDetailRecord.objects.filter(conversation=t.conversation).first()
        
        # 2. Match by stream SID if available
        if (not cdr or not cdr.recording_file_name) and t.conversation and t.conversation.stream_sid:
            sid = t.conversation.stream_sid.replace("stream_", "")
            cdr = CallDetailRecord.objects.filter(uniqueid=sid).exclude(recording_file_name="").first()
            if not cdr:
                cdr = CallDetailRecord.objects.filter(uniqueid=f"stream_{sid}").exclude(recording_file_name="").first()

        # 3. Match strictly by phone number AND Ice Make strategy key
        if (not cdr or not cdr.recording_file_name) and t.registered_mobile:
            clean_reg = "".join(filter(str.isdigit, str(t.registered_mobile)))[-10:]
            if clean_reg and t.created_at:
                cdr_phone = CallDetailRecord.objects.filter(
                    phone_number__icontains=clean_reg,
                    received_at__gte=t.created_at - timedelta(minutes=15),
                    received_at__lte=t.created_at + timedelta(minutes=15),
                    conversation__agent__role_template__role_name__icontains="Ice Make"
                ).exclude(
                    Q(conversation__agent__name__icontains="V2") |
                    Q(conversation__agent__role_template__role_name__icontains="V2") |
                    Q(did__icontains="7971019270")
                ).exclude(recording_file_name="").order_by("-received_at").first()
                if cdr_phone:
                    cdr = cdr_phone

        rec_url = getattr(cdr, "recording_file_name", "") or ""
        if rec_url and not rec_url.startswith("http"):
            if rec_url.startswith("/media/"):
                rec_url = request.build_absolute_uri(rec_url)
            else:
                rec_url = f"https://voice-bot.on-forge.com/recordings/{rec_url}"

        duration = getattr(cdr, "duration", 0) or 0
        disposition = getattr(cdr, "disposition", "ANSWERED") or "ANSWERED"
        caller_phone = getattr(cdr, "phone_number", "") or (t.conversation.user_number if t.conversation else t.registered_mobile)

        assigned_eng_name, assigned_eng_phone = resolve_engineer_for_state(t.city_state)

        from django.utils.timezone import localtime
        import zoneinfo as _zi
        ist_tz = _zi.ZoneInfo("Asia/Kolkata")

        created_at_formatted = ""
        if t.created_at:
            try:
                created_at_formatted = localtime(t.created_at, ist_tz).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                created_at_formatted = t.created_at.strftime("%Y-%m-%d %H:%M:%S")

        data.append({
            "id": f"voice_{t.id}",
            "source": "Voice Bot",
            "ticket_number": t.ticket_number,
            "customer_name": t.customer_name or "Not Provided",
            "registered_mobile": t.registered_mobile or "Not Provided",
            "caller_phone": caller_phone or t.registered_mobile or "Not Provided",
            "city_state": t.city_state or "Not Provided",
            "company_name": t.company_name or "Voice Channel",
            "machine_model_no": t.machine_model_no or "Not Provided",
            "issue_type": t.issue_type or "Other",
            "issue_description": t.issue_description or "Not Provided",
            "language": t.language,
            "created_at": created_at_formatted,
            "google_sheet_synced": t.google_sheet_synced,
            "recording_url": rec_url,
            "call_duration": duration,
            "call_status": disposition,
            "messages": [],
            "assigned_engineer": assigned_eng_name,
            "engineer_phone": assigned_eng_phone,
        })

    # 📥 FETCH LIVE WHATSAPP BOT INQUIRIES FROM EXTERNAL API
    # Only hit external WhatsApp API on manual refresh / initial load, or if cache empty.
    should_fetch_wa = (
        request.GET.get("skip_whatsapp") != "1" and (
            request.GET.get("fetch_whatsapp") == "1" or
            request.GET.get("auto") != "1" or
            _ICEMAKE_WHATSAPP_CACHE.get("updated_at") is None
        )
    )
    # Reuse a very fresh cache (<20s) instead of hitting the slow external API again
    _wa_upd = _ICEMAKE_WHATSAPP_CACHE.get("updated_at")
    if should_fetch_wa and _wa_upd is not None and _ICEMAKE_WHATSAPP_CACHE.get("tickets"):
        from django.utils import timezone as _tzc
        if (_tzc.now() - _wa_upd).total_seconds() < 20:
            should_fetch_wa = False

    whatsapp_tickets = []
    if should_fetch_wa:
        try:
            token = "1272077585997381"
            base_wa_url = f"https://whatsappcrmsaas-emdke9dnb4f8bne6.centralindia-01.azurewebsites.net/api/icemake/data/?token={token}"
            wa_resp = _requests.get(base_wa_url, timeout=10)
            if wa_resp.status_code == 200:
                wa_json = wa_resp.json()
                total_pages = wa_json.get("total_pages", 1)
                all_convs = wa_json.get("conversations", [])

                # Fetch remaining pages IN PARALLEL (was sequential => very slow)
                if total_pages > 1:
                    from concurrent.futures import ThreadPoolExecutor

                    def _fetch_wa_page(pg):
                        try:
                            r = _requests.get(f"{base_wa_url}&page={pg}", timeout=8)
                            if r.status_code == 200:
                                return r.json().get("conversations", [])
                        except Exception:
                            pass
                        return []

                    with ThreadPoolExecutor(max_workers=min(10, total_pages - 1)) as pool:
                        for page_convs in pool.map(_fetch_wa_page, range(2, total_pages + 1)):
                            all_convs.extend(page_convs)

                for conv in all_convs:
                    t_data = conv.get("ticket_data") or {}
                    cust = conv.get("customer") or {}

                    ticket_no = t_data.get("ticket_no") or f"WA-{conv.get('id')}"
                    cust_name = t_data.get("name") or cust.get("name") or "WhatsApp Customer"
                    registered_mobile = t_data.get("registered_mobile") or cust.get("whatsapp_number") or ""
                    city = t_data.get("city") or ""
                    state = t_data.get("state") or ""
                    city_state = f"{city}, {state}".strip(", ") if (city or state) else "Not Provided"
                    issue_type = t_data.get("complaint_type") or "WhatsApp Inquiry"
                    issue_desc = t_data.get("issue_desc") or ""

                    messages = conv.get("messages", [])
                    if not issue_desc and messages:
                        for m in reversed(messages):
                            if m.get("direction") == "inbound" and m.get("content"):
                                issue_desc = m.get("content")
                                break

                    created_at_str = conv.get("created_at") or ""
                    if created_at_str:
                        try:
                            import datetime as _dt
                            from django.utils import timezone as _tz
                            if "T" in created_at_str:
                                clean_ts = created_at_str.rstrip("Z")
                                parsed_dt = _dt.datetime.fromisoformat(clean_ts)
                                if parsed_dt.tzinfo is None:
                                    parsed_dt = _tz.make_aware(parsed_dt, _tz.utc)
                                created_at_str = _tz.localtime(parsed_dt, _zi.ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
                        except Exception:
                            if "T" in created_at_str:
                                created_at_str = created_at_str.replace("T", " ").split(".")[0]

                    wa_assigned_name = t_data.get("assigned_engineer")
                    wa_assigned_phone = t_data.get("engineer_phone")
                    if not wa_assigned_name or wa_assigned_name == "Not Assigned":
                        wa_assigned_name, wa_assigned_phone = resolve_engineer_for_state(city_state)

                    whatsapp_tickets.append({
                        "id": f"wa_{conv.get('id')}",
                        "source": "WhatsApp Bot",
                        "ticket_number": ticket_no if ticket_no else f"WA-{conv.get('id')}",
                        "customer_name": cust_name,
                        "registered_mobile": registered_mobile,
                        "caller_phone": cust.get("whatsapp_number") or conv.get("customer_phone") or registered_mobile,
                        "city_state": city_state,
                        "company_name": t_data.get("pincode") or "WhatsApp Channel",
                        "machine_model_no": t_data.get("complaint_type") or "WhatsApp Bot",
                        "issue_type": issue_type if issue_type else "WhatsApp Inquiry",
                        "issue_description": issue_desc if issue_desc else "WhatsApp Conversation",
                        "language": "en",
                        "created_at": created_at_str,
                        "google_sheet_synced": True if conv.get("bot_state") == "TICKET_GENERATED" else False,
                        "recording_url": "",
                        "call_duration": 0,
                        "call_status": "TICKET_GENERATED" if conv.get("bot_state") == "TICKET_GENERATED" else conv.get("status", "IN_PROGRESS"),
                        "messages": messages,
                        "assigned_engineer": wa_assigned_name,
                        "engineer_phone": wa_assigned_phone or "",
                    })
            from django.utils import timezone as _tz
            _ICEMAKE_WHATSAPP_CACHE["tickets"] = whatsapp_tickets
            _ICEMAKE_WHATSAPP_CACHE["updated_at"] = _tz.now()
        except Exception as e_wa:
            print(f"⚠️ Error fetching WhatsApp CRM API data: {e_wa}")
            whatsapp_tickets = _ICEMAKE_WHATSAPP_CACHE.get("tickets", [])
    else:
        whatsapp_tickets = _ICEMAKE_WHATSAPP_CACHE.get("tickets", [])

    all_tickets = data + whatsapp_tickets
    all_tickets.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)

    # ── CALCULATE VOICE AGENT ALLOCATED & REMAINING MINUTES ──
    from agents.models import VoiceAgent
    ice_agent = None
    if hasattr(request.user, "profile") and request.user.profile and request.user.profile.assigned_agent and "ice" in request.user.profile.assigned_agent.name.lower():
        ice_agent = request.user.profile.assigned_agent
    if not ice_agent:
        ice_agent = VoiceAgent.objects.filter(role_template__role_name__icontains="Ice Make").first()
    if not ice_agent:
        ice_agent = VoiceAgent.objects.filter(name__icontains="Ice Make").first()

    allocated_minutes = ice_agent.minutes_quota if ice_agent else 5000
    used_minutes = ice_agent.used_minutes if ice_agent else 0.0
    remaining_minutes = round(max(allocated_minutes - used_minutes, 0), 1) if ice_agent else 5000.0

    return Response({
        "tickets": all_tickets,
        "total_count": len(all_tickets),
        "voice_count": len(data),
        "whatsapp_count": len(whatsapp_tickets),
        "allocated_minutes": allocated_minutes,
        "used_minutes": used_minutes,
        "remaining_minutes": remaining_minutes,
    })


_ICEMAKE_V2_WHATSAPP_CACHE = {
    "tickets": [],
    "updated_at": None
}


def icemake_v2_dashboard_page(request):
    """Renders the dedicated ICEMAKE V2 Voice Agent Support Dashboard page."""
    from django.shortcuts import render
    return render(request, "icemake_v2_dashboard.html")


@api_view(["GET"])
def icemake_v2_dashboard_data(request):
    """
    Returns JSON array of all Icemake V2 tickets joined with CallDetailRecord,
    incorporating all entities from the Ice Make V2 flow:
    - Ticket Number
    - Customer Name
    - Selected Language (hi, gu, te, pa, bn, mr, ta, kn, ml, en)
    - Calling State & City
    - Address / Company Name
    - 6-digit Pincode
    - Registered Mobile Number (user verified)
    - Calling SIM Number (from CDR)
    - Machine Serial Number (mandatory in V2 flow)
    - Product Category / Machine Model
    - Issue Root Cause Category (AI classified)
    - Detailed Technical Issue Description
    - Assigned State Service Engineer & Contact
    - Audio Recording URL & Duration
    - Google Sheets Sync Status
    - IST Created Timestamp
    - Agent Minutes Quota vs Remaining
    """
    global _ICEMAKE_V2_WHATSAPP_CACHE
    from datetime import timedelta
    from django.db.models import Q
    from icemake_bot.models import IcemakeTicket
    from conversations.models import CallDetailRecord
    from agents.models import VoiceAgent
    from django.utils.timezone import localtime
    import zoneinfo as _zi
    import requests as _requests

    ist_tz = _zi.ZoneInfo("Asia/Kolkata")

    # Filter tickets specifically created by Ice Make Support Agent V2 (strictly isolate from V1)
    tickets = IcemakeTicket.objects.filter(
        Q(conversation__agent__name__icontains="V2") | 
        Q(conversation__agent__role_template__role_name__icontains="V2")
    ).exclude(
        conversation__agent__name__iexact="Ice Make Support Agent"
    ).select_related("conversation").order_by("-created_at")

    # State engineer resolution from icemake_v2_bot
    try:
        from icemake_v2_bot.strategy import get_engineer_for_state
    except Exception:
        def get_engineer_for_state(loc):
            return "919727744566", "Mr Uchit"

    data = []
    for t in tickets:
        cdr = None
        # 1. Direct match on conversation CDR
        if t.conversation:
            cdr = CallDetailRecord.objects.filter(conversation=t.conversation).exclude(recording_file_name="").first()
            if not cdr:
                cdr = CallDetailRecord.objects.filter(conversation=t.conversation).first()

        # 2. Match by stream SID if available
        if (not cdr or not cdr.recording_file_name) and t.conversation and t.conversation.stream_sid:
            sid = t.conversation.stream_sid.replace("stream_", "")
            cdr = CallDetailRecord.objects.filter(uniqueid=sid).exclude(recording_file_name="").first()
            if not cdr:
                cdr = CallDetailRecord.objects.filter(uniqueid=f"stream_{sid}").exclude(recording_file_name="").first()

        # 3. Match by phone number and V2 agent within time window
        if (not cdr or not cdr.recording_file_name) and t.registered_mobile:
            clean_reg = "".join(filter(str.isdigit, str(t.registered_mobile)))[-10:]
            if clean_reg and t.created_at:
                cdr_phone = CallDetailRecord.objects.filter(
                    phone_number__icontains=clean_reg,
                    received_at__gte=t.created_at - timedelta(minutes=15),
                    received_at__lte=t.created_at + timedelta(minutes=15),
                    conversation__agent__name__icontains="V2"
                ).exclude(recording_file_name="").order_by("-received_at").first()
                if cdr_phone:
                    cdr = cdr_phone

        rec_url = getattr(cdr, "recording_file_name", "") or ""
        if rec_url and not rec_url.startswith("http"):
            if rec_url.startswith("/media/"):
                rec_url = request.build_absolute_uri(rec_url)
            else:
                rec_url = f"https://voice-bot.on-forge.com/recordings/{rec_url}"

        duration = getattr(cdr, "duration", 0) or 0
        disposition = getattr(cdr, "disposition", "ANSWERED") or "ANSWERED"
        caller_phone = getattr(cdr, "phone_number", "") or (t.conversation.user_number if t.conversation else t.registered_mobile)

        # Assigned Engineer from location
        eng_phone, eng_name = get_engineer_for_state(t.city_state)

        # Created at in IST
        created_at_formatted = ""
        if t.created_at:
            try:
                created_at_formatted = localtime(t.created_at, ist_tz).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                created_at_formatted = t.created_at.strftime("%Y-%m-%d %H:%M:%S")

        # Parse city vs state if combined
        city_part = ""
        state_part = ""
        if t.city_state:
            parts = [p.strip() for p in t.city_state.split(",") if p.strip()]
            if len(parts) >= 2:
                city_part = parts[0]
                state_part = parts[1]
            elif len(parts) == 1:
                state_part = parts[0]

        data.append({
            "id": f"v2_{t.id}",
            "source": "Ice Make V2 Voice Agent",
            "ticket_number": t.ticket_number,
            "customer_name": t.customer_name or "Customer",
            "language": t.language or "en",
            "registered_mobile": t.registered_mobile or "Not Provided",
            "caller_phone": caller_phone or t.registered_mobile or "Not Provided",
            "city": city_part or "Not Provided",
            "state": state_part or t.city_state or "Not Provided",
            "city_state": t.city_state or "Not Provided",
            "pin_code": t.pin_code or "",
            "address": t.company_name or "Not Provided",
            "machine_sr_no": t.machine_sr_no or "Not Provided",
            "machine_model_no": t.machine_model_no or "Deep Freezer",
            "issue_type": t.issue_type or "General Maintenance / Service",
            "issue_description": t.issue_description or "Not Provided",
            "google_sheet_synced": bool(t.google_sheet_synced),
            "recording_url": rec_url,
            "call_duration": duration,
            "call_status": disposition,
            "assigned_engineer": eng_name,
            "engineer_phone": eng_phone,
            "created_at": created_at_formatted,
            "cdr_id": cdr.id if cdr else None,
            "messages": [],
        })

    # 📥 FETCH LIVE WHATSAPP BOT INQUIRIES FOR ICEMAKE V2 (Deep Freezer) FROM EXTERNAL API
    should_fetch_wa = (
        request.GET.get("skip_whatsapp") != "1" and (
            request.GET.get("fetch_whatsapp") == "1" or
            request.GET.get("auto") != "1" or
            _ICEMAKE_V2_WHATSAPP_CACHE.get("updated_at") is None
        )
    )
    _wa_upd = _ICEMAKE_V2_WHATSAPP_CACHE.get("updated_at")
    if should_fetch_wa and _wa_upd is not None and _ICEMAKE_V2_WHATSAPP_CACHE.get("tickets"):
        from django.utils import timezone as _tzc
        if (_tzc.now() - _wa_upd).total_seconds() < 20:
            should_fetch_wa = False

    whatsapp_tickets = []
    if should_fetch_wa:
        try:
            wa_token = "1496595393530088"
            base_wa_url = f"https://whatsappcrmsaas-emdke9dnb4f8bne6.centralindia-01.azurewebsites.net/api/icemake-df/data/?token={wa_token}"
            wa_resp = _requests.get(base_wa_url, timeout=10)
            if wa_resp.status_code == 200:
                wa_json = wa_resp.json()
                total_pages = wa_json.get("total_pages", 1)
                all_convs = wa_json.get("conversations", [])

                if total_pages > 1:
                    from concurrent.futures import ThreadPoolExecutor

                    def _fetch_v2_wa_page(pg):
                        try:
                            r = _requests.get(f"{base_wa_url}&page={pg}", timeout=8)
                            if r.status_code == 200:
                                return r.json().get("conversations", [])
                        except Exception:
                            pass
                        return []

                    with ThreadPoolExecutor(max_workers=min(10, total_pages - 1)) as pool:
                        for page_convs in pool.map(_fetch_v2_wa_page, range(2, total_pages + 1)):
                            all_convs.extend(page_convs)

                for conv in all_convs:
                    t_data = conv.get("ticket_data") or {}
                    cust = conv.get("customer") or {}

                    ticket_no = t_data.get("ticket_no") or t_data.get("ticket_number") or f"WA-{conv.get('id')}"
                    cust_name = t_data.get("name") or t_data.get("customer_name") or cust.get("name") or "WhatsApp Customer"
                    registered_mobile = t_data.get("registered_mobile") or t_data.get("mobile") or cust.get("whatsapp_number") or ""
                    city = t_data.get("city") or ""
                    state = t_data.get("state") or ""
                    city_state = f"{city}, {state}".strip(", ") if (city or state) else "Not Provided"
                    pin_code = str(t_data.get("pincode") or t_data.get("pin_code") or "").strip()
                    address = t_data.get("address") or t_data.get("company_name") or "WhatsApp Channel"
                    machine_sr = (
                        t_data.get("machine_sr_no")
                        or t_data.get("serial_no")
                        or t_data.get("serial_number")
                        or t_data.get("model_number")
                        or conv.get("model_number")
                        or "Not Provided"
                    )
                    if str(machine_sr).strip() in ["", "-", "None", "null"]:
                        machine_sr = "Not Provided"
                    machine_model = t_data.get("machine_model_no") or t_data.get("product_name") or t_data.get("complaint_type") or "Deep Freezer"
                    issue_type = t_data.get("issue_type") or t_data.get("complaint_type") or "WhatsApp Inquiry"
                    issue_desc = t_data.get("issue_desc") or t_data.get("issue_description") or ""

                    messages = conv.get("messages", [])
                    if not issue_desc and messages:
                        for m in reversed(messages):
                            if m.get("direction") == "inbound" and m.get("content"):
                                issue_desc = m.get("content")
                                break

                    created_at_str = conv.get("created_at") or ""
                    if created_at_str:
                        try:
                            import datetime as _dt
                            from django.utils import timezone as _tz
                            if "T" in created_at_str:
                                clean_ts = created_at_str.rstrip("Z")
                                parsed_dt = _dt.datetime.fromisoformat(clean_ts)
                                if parsed_dt.tzinfo is None:
                                    parsed_dt = _tz.make_aware(parsed_dt, _tz.utc)
                                created_at_str = _tz.localtime(parsed_dt, ist_tz).strftime("%Y-%m-%d %H:%M:%S")
                        except Exception:
                            if "T" in created_at_str:
                                created_at_str = created_at_str.replace("T", " ").split(".")[0]

                    wa_eng_name = t_data.get("assigned_engineer")
                    wa_eng_phone = t_data.get("engineer_phone")
                    if not wa_eng_name or wa_eng_name == "Not Assigned":
                        wa_eng_phone, wa_eng_name = get_engineer_for_state(city_state)

                    whatsapp_tickets.append({
                        "id": f"wa_v2_{conv.get('id')}",
                        "source": "WhatsApp Bot",
                        "ticket_number": ticket_no,
                        "customer_name": cust_name,
                        "language": t_data.get("language") or "en",
                        "registered_mobile": registered_mobile or "Not Provided",
                        "caller_phone": cust.get("whatsapp_number") or conv.get("customer_phone") or registered_mobile or "Not Provided",
                        "city": city or "Not Provided",
                        "state": state or city_state or "Not Provided",
                        "city_state": city_state,
                        "pin_code": pin_code,
                        "address": address,
                        "machine_sr_no": machine_sr,
                        "machine_model_no": machine_model,
                        "issue_type": issue_type,
                        "issue_description": issue_desc or "WhatsApp Conversation",
                        "google_sheet_synced": True if conv.get("bot_state") == "TICKET_GENERATED" else False,
                        "recording_url": "",
                        "call_duration": 0,
                        "call_status": "TICKET_GENERATED" if conv.get("bot_state") == "TICKET_GENERATED" else conv.get("status", "IN_PROGRESS"),
                        "assigned_engineer": wa_eng_name,
                        "engineer_phone": wa_eng_phone or "",
                        "created_at": created_at_str,
                        "cdr_id": None,
                        "messages": messages,
                    })
            from django.utils import timezone as _tz
            _ICEMAKE_V2_WHATSAPP_CACHE["tickets"] = whatsapp_tickets
            _ICEMAKE_V2_WHATSAPP_CACHE["updated_at"] = _tz.now()
        except Exception as e_wa:
            print(f"⚠️ Error fetching V2 WhatsApp CRM API data: {e_wa}")
            whatsapp_tickets = _ICEMAKE_V2_WHATSAPP_CACHE.get("tickets", [])
    else:
        whatsapp_tickets = _ICEMAKE_V2_WHATSAPP_CACHE.get("tickets", [])

    all_tickets = data + whatsapp_tickets
    # Sort newest first
    all_tickets.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)

    # Agent minutes quota calculation for Ice Make V2
    v2_agent = VoiceAgent.objects.filter(
        Q(name__icontains="V2") & Q(name__icontains="Ice Make")
    ).first()
    if not v2_agent:
        v2_agent = VoiceAgent.objects.filter(
            Q(role_template__role_name__icontains="V2") & Q(role_template__role_name__icontains="Ice Make")
        ).first()

    allocated_minutes = v2_agent.minutes_quota if v2_agent else 5000
    used_minutes = v2_agent.used_minutes if v2_agent else 0.0
    remaining_minutes = round(max(allocated_minutes - used_minutes, 0), 1) if v2_agent else 5000.0

    synced_count = sum(1 for item in all_tickets if item["google_sheet_synced"])
    verified_serial_count = sum(1 for item in all_tickets if item["machine_sr_no"] and str(item["machine_sr_no"]).lower() not in ["not provided", "unknown", ""])

    return Response({
        "tickets": all_tickets,
        "total_count": len(all_tickets),
        "voice_count": len(data),
        "whatsapp_count": len(whatsapp_tickets),
        "synced_count": synced_count,
        "pending_count": len(all_tickets) - synced_count,
        "verified_serial_count": verified_serial_count,
        "allocated_minutes": allocated_minutes,
        "used_minutes": used_minutes,
        "remaining_minutes": remaining_minutes,
    })


@api_view(["GET", "OPTIONS"])
def proxy_audio(request):
    """
    Proxies external audio recording URLs so HTML5 audio element can stream them
    inline without CORS restrictions or missing auth headers, and enables direct
    file attachment downloading when requested with download=1.
    """
    import os
    import requests as _requests
    from urllib.parse import urlparse, parse_qs, unquote
    from django.http import StreamingHttpResponse, HttpResponse

    if request.method == "OPTIONS":
        res = HttpResponse(status=200)
        res["Access-Control-Allow-Origin"] = "*"
        res["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        res["Access-Control-Allow-Headers"] = "*"
        return res

    audio_url = request.GET.get("url", "")
    if not audio_url:
        return HttpResponse("Missing url parameter", status=400)

    try:
        # ✅ Recursively unwrap any nested proxy-audio URLs (e.g. /conversations/proxy-audio/?url=... or /api/proxy-audio/?url=...)
        while ("proxy-audio" in audio_url and "url=" in audio_url) or audio_url.startswith("%2F") or audio_url.startswith("/"):
            if "url=" in audio_url:
                idx = audio_url.find("url=")
                audio_url = unquote(audio_url[idx + 4:])
            else:
                audio_url = unquote(audio_url)
            audio_url = audio_url.strip()
            if audio_url.startswith("http://") or audio_url.startswith("https://"):
                break

        audio_url = audio_url.strip()
        if not audio_url.startswith("http://") and not audio_url.startswith("https://"):
            return HttpResponse(f"Invalid audio URL format: {audio_url}", status=400)

        headers = {}

        # ✅ Convert *.sarvam.ai/media URLs (e.g. indus.sarvam.ai or agents.sarvam.ai) → apps.sarvam.ai analytics recording URLs
        # The /media URL requires browser session cookie login; the analytics API accepts X-API-Key header.
        if "sarvam.ai" in audio_url and "/media" in audio_url:
            try:
                from conversations.models import SarvamAgent
                parsed = urlparse(audio_url)
                qs = parse_qs(parsed.query)
                org_id = (qs.get("org_id") or [""])[0]
                ws_id = (qs.get("workspace_id") or [""])[0]
                app_id = (qs.get("app_id") or [""])[0]
                interaction_id = (qs.get("interaction_id") or [""])[0]

                # Look up correct API key from DB for this app_id
                agent = SarvamAgent.objects.filter(app_id=app_id, is_active=True).first() if app_id else None
                api_key = (agent.api_key if agent and agent.api_key else os.getenv("SARVAM_AGENT_API_KEY", "")).strip()

                if org_id and ws_id and app_id and interaction_id:
                    # Build the correct analytics recording API URL
                    audio_url = (
                        f"https://apps.sarvam.ai/api/analytics/v1"
                        f"/{org_id}/{ws_id}/{app_id}/recordings/{interaction_id}"
                    )
                    headers["X-API-Key"] = api_key
                    headers["api-subscription-key"] = api_key
                    print(f"🔄 [PROXY AUDIO] Converted media URL to analytics URL for app_id={app_id} (API key: {'Found' if api_key else 'Missing'})")
            except Exception as conv_err:
                print(f"⚠️ [PROXY AUDIO] URL conversion failed: {conv_err}")

        # ✅ For apps.sarvam.ai analytics URLs, smart API key lookup by app_id
        elif "apps.sarvam.ai" in audio_url or "sarvam.ai" in audio_url:
            api_key = os.getenv("SARVAM_AGENT_API_KEY", "").strip()
            try:
                from conversations.models import SarvamAgent
                url_parts = audio_url.split("/")
                if "recordings" in url_parts:
                    rec_idx = url_parts.index("recordings")
                    if rec_idx >= 1:
                        url_app_id = url_parts[rec_idx - 1]
                        matched_agent = SarvamAgent.objects.filter(
                            app_id=url_app_id, is_active=True
                        ).first()
                        if matched_agent and matched_agent.api_key:
                            api_key = matched_agent.api_key.strip()
            except Exception:
                pass
            headers["X-API-Key"] = api_key
            headers["api-subscription-key"] = api_key

        # Forward Range header if browser sent one (essential for seeking/duration in HTML5 audio)
        range_header = request.META.get("HTTP_RANGE")
        if range_header:
            headers["Range"] = range_header

        req = _requests.get(audio_url, headers=headers, stream=True, timeout=20, allow_redirects=True)
        if req.status_code not in (200, 206):
            return HttpResponse(f"Failed to fetch audio: {req.status_code}", status=req.status_code)

        # Detect login redirect (HTML page returned instead of audio)
        content_type = req.headers.get("Content-Type", "audio/mpeg")
        if "text/html" in content_type:
            return HttpResponse("Recording not accessible (authentication required). Use Sync from Sarvam to refresh.", status=403)

        # Safe chunk generator to prevent ChunkedEncodingError / IncompleteRead crashes in ASGI (Daphne)
        def stream_chunks():
            try:
                for chunk in req.iter_content(chunk_size=8192):
                    if chunk:
                        yield chunk
            except Exception as stream_err:
                print(f"⚠️ [PROXY AUDIO STREAM]: Media stream ended/interrupted: {stream_err}")

        response = StreamingHttpResponse(
            stream_chunks(),
            status=req.status_code,
            content_type=content_type
        )

        is_download = request.GET.get("download", "").lower() in ("1", "true", "yes")
        raw_filename = request.GET.get("filename", "").strip()
        if not raw_filename:
            ext = ".mp3"
            if "wav" in content_type.lower() or audio_url.lower().endswith(".wav"):
                ext = ".wav"
            elif "ogg" in content_type.lower() or audio_url.lower().endswith(".ogg"):
                ext = ".ogg"
            filename = f"recording{ext}"
        else:
            import re
            filename = re.sub(r'[^a-zA-Z0-9_.-]', '_', raw_filename)
            if not any(filename.lower().endswith(e) for e in [".mp3", ".wav", ".ogg", ".m4a", ".aac"]):
                filename += ".mp3"

        if is_download:
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            response["Access-Control-Expose-Headers"] = "Content-Disposition"
        else:
            response["Content-Disposition"] = "inline"

        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response["Access-Control-Allow-Headers"] = "*"
        response["Accept-Ranges"] = "bytes"
        if "Content-Length" in req.headers:
            response["Content-Length"] = req.headers["Content-Length"]
        if "Content-Range" in req.headers:
            response["Content-Range"] = req.headers["Content-Range"]
        return response
    except Exception as e:
        return HttpResponse(f"Error streaming audio: {str(e)}", status=500)


def ranged_media_serve(request, path):
    """
    Serves local media files with HTTP 206 Partial Content (Range request) support
    so HTML5 audio/video elements in Chrome, Edge, and Safari can stream, seek, 
    and play full audio recordings from start to finish without stopping early.
    """
    import os
    import re
    from django.conf import settings
    from django.http import HttpResponse, Http404, FileResponse

    file_path = os.path.join(settings.MEDIA_ROOT, path)
    if not os.path.exists(file_path):
        raise Http404("Media file not found")

    file_size = os.path.getsize(file_path)
    range_header = request.META.get('HTTP_RANGE', '').strip()
    range_match = re.match(r'bytes=(\d+)-(\d+)?', range_header)

    if range_match:
        start = int(range_match.group(1))
        end = int(range_match.group(2)) if range_match.group(2) else file_size - 1
        if start >= file_size:
            return HttpResponse(status=416)

        end = min(end, file_size - 1)
        length = end - start + 1

        with open(file_path, 'rb') as f:
            f.seek(start)
            data = f.read(length)

        response = HttpResponse(data, status=206, content_type='audio/mpeg')
        response['Content-Range'] = f'bytes {start}-{end}/{file_size}'
        response['Content-Length'] = str(length)
        response['Accept-Ranges'] = 'bytes'
        return response

    response = FileResponse(open(file_path, 'rb'), content_type='audio/mpeg')
    response['Content-Length'] = str(file_size)
    response['Accept-Ranges'] = 'bytes'
    return response


# ======================================================
# SARVAM AI AGENT LEADS & SCREENING DASHBOARD
# ======================================================

def _get_user_allowed_sarvam_agents(user):
    """
    Helper for multi-tenant Sarvam agent access control.
    - Superusers (is_superuser=True) get access to all active Sarvam agents.
    - Regular users with assigned_sarvam_agents get access ONLY to those assigned agents.
    - Sub-users created by an owner inherit the creator's assigned_sarvam_agents if not explicitly assigned.
    - Regular users with no assigned_sarvam_agents get no access (empty QuerySet).
    """
    from conversations.models import SarvamAgent
    if not user or not user.is_authenticated:
        return False, SarvamAgent.objects.filter(is_active=True)
    if user.is_superuser:
        return True, SarvamAgent.objects.filter(is_active=True)
    if hasattr(user, 'profile') and user.profile:
        assigned = user.profile.assigned_sarvam_agents.filter(is_active=True)
        if assigned.exists():
            return False, assigned
        # Fallback for sub-users: check assigned_sarvam_agents of creator
        if user.profile.created_by:
            creator_profile = getattr(user.profile.created_by, 'profile', None)
            if creator_profile:
                creator_assigned = creator_profile.assigned_sarvam_agents.filter(is_active=True)
                if creator_assigned.exists():
                    return False, creator_assigned
    return False, SarvamAgent.objects.none()


def sarvam_leads_page(request, agent_slug=None):
    """Renders Sarvam AI Agent Leads & Candidate Screening Dashboard."""
    from conversations.models import SarvamAgent
    from django.shortcuts import redirect
    from django.db import OperationalError, close_old_connections

    # Ensure we start with a fresh connection — avoids inheriting a stale or
    # dead connection if a prior request timed out.
    close_old_connections()

    try:
        is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)
        all_agent_objs = allowed_agent_objs.order_by("name")

        # If user hits /sarvam-leads/ without slug, redirect to their first allowed agent slug
        if not agent_slug and all_agent_objs.exists():
            first_agent = all_agent_objs.first()
            if first_agent and first_agent.slug:
                return redirect(f"/api/sarvam/{first_agent.slug}/leads/")

        # Resolve sarvam_agent for this page
        sarvam_agent = None
        if agent_slug:
            sarvam_agent = all_agent_objs.filter(slug=agent_slug).first()

        # If the requested slug is not allowed or doesn't exist, fallback to first allowed agent
        if not sarvam_agent and all_agent_objs.exists():
            first_agent = all_agent_objs.first()
            if agent_slug and first_agent.slug != agent_slug:
                return redirect(f"/api/sarvam/{first_agent.slug}/leads/")
            sarvam_agent = first_agent

        # Build list of active agents for the nav switcher with minutes details
        all_agents = []
        for ag in all_agent_objs:
            all_agents.append({
                "name": ag.name,
                "slug": ag.slug,
                "agent_phone": ag.agent_phone,
                "allocated_minutes": ag.allocated_minutes,
                "remaining_minutes": ag.remaining_minutes,
                "is_exhausted": ag.is_minutes_exhausted,
            })

        context = {
            "agent_slug": sarvam_agent.slug if sarvam_agent else (agent_slug or "default"),
            "agent_name": sarvam_agent.name if sarvam_agent else "Voice AI Agent",
            "agent_phone": sarvam_agent.agent_phone if sarvam_agent else "",
            "all_agents": all_agents,
            "allocated_minutes": sarvam_agent.allocated_minutes if sarvam_agent else 5000.0,
            "used_minutes": sarvam_agent.total_used_minutes if sarvam_agent else 0.0,
            "remaining_minutes": sarvam_agent.remaining_minutes if sarvam_agent else 5000.0,
            "is_minutes_exhausted": sarvam_agent.is_minutes_exhausted if sarvam_agent else False,
            "usage_percentage": sarvam_agent.usage_percentage if sarvam_agent else 0.0,
        }
        return render(request, "sarvam_leads.html", context)

    except OperationalError as exc:
        # Database is temporarily at max_connections (happens during heavy campaigns).
        # Return a 503 so the load balancer can retry and the user sees a clear message.
        import logging
        logging.getLogger(__name__).error(
            "sarvam_leads_page: DB connection unavailable for agent_slug=%s — %s",
            agent_slug, exc
        )
        from django.http import HttpResponse
        return HttpResponse(
            "<html><body style='font-family:sans-serif;text-align:center;padding:60px'>"
            "<h2>⚙️ Dashboard temporarily busy</h2>"
            "<p>A campaign is running and the database is under heavy load.<br>"
            "Please refresh in a few seconds.</p>"
            "</body></html>",
            status=503,
        )


def classify_sarvam_lead_status(status=None, summary=None, transcript=None, duration_seconds=0):
    """
    Intelligently classifies a Sarvam AI call into standardized CRM lead statuses:
    - 'INTERVIEW': Interested / High Intent / Store Visit / Budget / Upgrade discussed
    - 'CALLBACK': Callback Requested / WhatsApp Offers / Festive Offers Requested / Follow-up
    - 'NOT_INTERESTED': Explicitly declined, not interested, rejected, dropped without interest
    - 'NO_ANSWER': Missed, busy, no answer, dialing failure
    - 'MISMATCH': Requirements / role mismatch
    - 'COMPLETED': Neutral completed conversation
    """
    # 0. Explicit Sarvam CDR User Status (highest priority when provided by Sarvam)
    if isinstance(summary, dict) and summary.get("status_source") == "sarvam_cdr":
        sarvam_st = str(summary.get("sarvam_status") or "").upper().strip()
        if sarvam_st in ["INTERESTED", "HIGH_INTENT", "INTERVIEW", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
            return "INTERVIEW"
        elif sarvam_st in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
            return "CALLBACK"
        elif sarvam_st in ["NOT_INTERESTED", "DECLINED", "REJECTED"]:
            return "NOT_INTERESTED"
        elif sarvam_st in ["MISMATCH", "ROLE_MISMATCH"]:
            return "MISMATCH"
        elif sarvam_st in ["GENERAL_INQUIRY", "COMPLETED", "ANSWERED"]:
            return "COMPLETED"

    # 1. Explicit concrete DB status (ensures row badge ALWAYS matches Stat Cards, Filters & Kanban)
    raw_status = (str(status) if status else "").upper().strip()
    if raw_status in ["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
        return "INTERVIEW"
    elif raw_status in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
        return "CALLBACK"
    elif raw_status in ["NOT_INTERESTED", "DECLINED", "REJECTED"]:
        return "NOT_INTERESTED"
    elif raw_status in ["MISMATCH", "ROLE_MISMATCH"]:
        return "MISMATCH"
    elif raw_status in ["NO_ANSWER", "MISSED", "BUSY", "FAILED", "CANCELLED", "TIMEOUT", "UNREACHABLE"]:
        return "NO_ANSWER"

    # 2. Direct AI Analysis Result from summary dictionary (when DB status is still generic e.g. COMPLETED)
    if isinstance(summary, dict):
        ai_status = str(summary.get("final_status") or summary.get("customer_intent") or "").upper().strip()
        if ai_status in ["INTERESTED", "HIGH_INTENT", "INTERVIEW", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
            return "INTERVIEW"
        elif ai_status in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
            return "CALLBACK"
        elif ai_status in ["NOT_INTERESTED", "DECLINED", "REJECTED"]:
            return "NOT_INTERESTED"
        elif ai_status in ["NO_ANSWER", "MISSED", "BUSY", "FAILED", "CANCELLED", "TIMEOUT"]:
            return "NO_ANSWER"
        elif ai_status in ["MISMATCH", "ROLE_MISMATCH"]:
            return "MISMATCH"
        elif ai_status in ["GENERAL_INQUIRY", "COMPLETED", "ANSWERED"]:
            # If explicit AI call_summary exists and wasn't classified as interested, keep it COMPLETED
            if summary.get("call_summary"):
                return "COMPLETED"

    try:
        dur = float(duration_seconds or 0)
    except (ValueError, TypeError):
        dur = 0.0

    if dur <= 0 and raw_status in ["NO_ANSWER", "PENDING", "DIALING", "QUEUED"]:
        return "NO_ANSWER"

    # 3. Fallback keyword check ONLY on summary + USER turns (never match the AI bot's own questions!)
    text_corpus = [raw_status]
    if isinstance(summary, dict):
        for k, v in summary.items():
            if isinstance(v, str):
                text_corpus.append(v)
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        role_val = str(item.get("role") or "").lower().strip()
                        if role_val in ("", "user", "customer", "caller"):
                            text_corpus.append(str(item.get("en_text") or item.get("text") or item.get("content") or ""))
                    elif isinstance(item, str):
                        text_corpus.append(item)
    elif isinstance(summary, str):
        text_corpus.append(summary)

    if transcript:
        tx_str = str(transcript)
        tx_lines = [ln.strip() for ln in tx_str.splitlines() if ln.strip()]
        user_only_lines = [
            ln for ln in tx_lines
            if ln.upper().startswith(("USER:", "CUSTOMER:", "CALLER:"))
        ]
        # If transcript has labeled speakers, inspect ONLY what the customer said; otherwise inspect full text
        if user_only_lines:
            text_corpus.extend(user_only_lines)
        elif not any(ln.upper().startswith(("AGENT:", "BOT:", "ASSISTANT:")) for ln in tx_lines):
            text_corpus.append(tx_str)

    text = " ".join(text_corpus).lower()

    # 2. NOT INTERESTED / DECLINED / DROPPED / WRONG NUMBER / ALREADY BOUGHT
    not_int_patterns = [
        "not interested", "not_interested", "declined", "rejected", "no need", "wrong number",
        "refused", "hung up immediately", "did not want", "don't want", "dont want", "not looking for",
        "ended without a response", "stalled before", "no response from", "no thanks",
        "stop calling", "do not call", "nahi chahiye", "nahi lena", "interest nahi hai", "interested nahi",
        "phone rakho", "dusri le li", "dusra le liya", "already bought", "already purchased", "nahi karna",
        "time nahi hai mere paas", "kyun phone kiya", "nahi chahiye bhai", "koi lena dena nahi",
        "નથી જોઈતું", "જરૂર નથી", "રસ નથી", "રોંગ નંબર", "નહિ જોઈએ", "નથી લેવું", "નથી કરવું",
        "લેલી છે", "ખરીદી લીધી", "ફોન મૂકો", "ફોન મુકો", "रुचि नहीं है", "नहीं चाहिए", "नहीं लेना",
        "नको आहे", "दुसरी घेतली", "फोन ठेवा"
    ]
    if any(p in text for p in not_int_patterns):
        return "NOT_INTERESTED"

    # 3. CALLBACK / OFFERS REQUESTED / WHATSAPP / BUSY / DRIVING
    callback_patterns = [
        "callback", "call back", "call later", "call you later", "talk later", "call tomorrow",
        "busy right now", "not available to talk", "call at a later time", "contact later",
        "driving", "in a meeting", "whatsapp", "festive offer", "festive offers", "send details",
        "send info", "share details", "send brochure", "send link", "send on whatsapp", "offers via whatsapp",
        "baad me phone", "baad me baat", "kal phone karna", "kal call karo", "sham ko phone",
        "મોકલી દો", "મોકલો", "ઓફર", "પછી ફોન", "પછી વાત", "કાલે ફોન", "કાલે કરજો",
        "હમણાં નહિ", "હમણાં ટાઈમ નથી", "ડ્રાઇવિંગ", "વોટ્સએપ", "ભેજ દેના", "भेज देना", "ડિટેલ્સ મોકલો",
        "बाद में बात", "कल करना", "कल फोन", "ड्राइविंग कर रहा हूँ", "व्हाट्सएप पर भेजें"
    ]
    if any(p in text for p in callback_patterns):
        return "CALLBACK"

    # 4. INTERESTED / HIGH INTENT / STORE VISIT / TEST DRIVE / UPGRADE / BUDGET / MODELS / BOOKING
    high_intent_patterns = [
        "expressed interest", "interested in", "interest in", "interested", "high intent",
        "budget of", "budget is", "looking to buy", "looking for", "upgrade", "upgrading",
        "purchase", "purchased", "visit the store", "store visit", "test drive", "demo",
        "available models", "models available", "confirmed", "schedule", "scheduled",
        "interview", "admission", "positive", "product inquiry", "new phone", "wants to buy",
        "ready to visit", "discount milega", "down payment", "loan ho jayega", "price kya hai",
        "kitna price", "kitne ki hai", "મોડેલ", "લેવું છે", "ખરીદવું", "સ્ટોર", "દુકાન", "બજેટ",
        "રૂપિયા", "આવીશ", "જોવું છે", "કયા કયા મોડેલ", "ટેસ્ટ ડ્રાઇવ", "ખરીદના", "लेना है", "रुचि",
        "दुकान आना", "मॉडल देखना", "टेस्ट ड्राइव", "बुक करना है", "एडमिशन"
    ]
    if any(p in text for p in high_intent_patterns):
        return "INTERVIEW"

    # 5. Any call with a transcript, AI summary, tags, or 2s+ talk is a Completed call (not Not Interested)
    has_any_summary_or_tags = isinstance(summary, dict) and bool(summary.get("call_summary") or summary.get("tags"))
    has_any_tx = bool(transcript and len(str(transcript).strip()) > 2)
    if has_any_summary_or_tags or has_any_tx or dur >= 2.0:
        return "COMPLETED"

    # 6. Very short (< 2s) calls with no conversation -> No Answer
    return "NO_ANSWER"


def _get_requirement_str(summary_dict, raw_pos=None):
    """
    Helper function for universal requirement resolution from summary dict or raw position.
    """
    if isinstance(summary_dict, dict):
        for key in ["car_model", "product_interest", "product_name", "flat_type", "loan_type", "course_name", "requirement", "interest"]:
            v = summary_dict.get(key)
            if v and str(v).strip() and str(v).strip().lower() not in ["none", "null", "unknown", "n/a", "candidate", "customer"]:
                return str(v).strip()
    if raw_pos and str(raw_pos).strip() and str(raw_pos).strip().lower() not in ["none", "null", "unknown", "n/a", "candidate", "customer", "admission counselor"]:
        return str(raw_pos).strip()
    return "General Inquiry"


def _persist_remote_items(items_to_save, agent):
    """Background thread: safely upsert each remote Sarvam item into SarvamCallRecord."""
    from django.db import close_old_connections
    from conversations.models import SarvamCallRecord
    close_old_connections()
    try:
        for item, call_summary, candidate_name, final_status, clean_phone in items_to_save:
            iid = item.get("interaction_id")
            if not iid:
                continue
            try:
                # Build transcript from conversation_log if present
                conv_log = item.get("conversation_log") or []
                transcript_text = ""
                if conv_log and isinstance(conv_log, list):
                    transcript_text = "\n\n".join([
                        f"{m.get('role', 'speaker').upper()}: {m.get('en_text') or m.get('text') or ''}"
                        for m in conv_log
                    ])

                # Parse start_time
                start_time_raw = item.get("attempted_at") or item.get("start_datetime")
                start_time_val = None
                if start_time_raw:
                    try:
                        from django.utils.dateparse import parse_datetime
                        start_time_val = parse_datetime(str(start_time_raw))
                    except Exception:
                        pass

                defaults = {
                    "sarvam_agent": agent,
                    "candidate_name": candidate_name or "Customer",
                    "applied_position": _get_requirement_str(call_summary if isinstance(call_summary, dict) else {}, item.get("applied_position")),
                    "language": item.get("language_name", "hi-IN"),
                    "status": final_status or "COMPLETED",
                    "duration_seconds": round(float(item.get("duration_in_seconds", 0)), 1),
                    "audio_url": item.get("audio_url") or "",
                    "summary": call_summary if isinstance(call_summary, dict) else {},
                    "call_type": "Sarvam API",
                }
                if start_time_val:
                    defaults["start_time"] = start_time_val
                if transcript_text:
                    defaults["transcript"] = transcript_text
                if clean_phone:
                    defaults["phone_number"] = clean_phone

                # Safe upsert by interaction_id avoiding MultipleObjectsReturned
                existing_records = SarvamCallRecord.objects.filter(interaction_id=iid)
                obj = existing_records.first()
                if obj:
                    created = False
                    if existing_records.count() > 1:
                        existing_records.exclude(id=obj.id).delete()
                    needs_save = False
                    if not obj.audio_url and item.get("audio_url"):
                        obj.audio_url = item.get("audio_url")
                        needs_save = True
                    if not obj.transcript and transcript_text:
                        obj.transcript = transcript_text
                        needs_save = True
                    if not obj.sarvam_agent and agent:
                        obj.sarvam_agent = agent
                        needs_save = True
                    if needs_save:
                        obj.save()
                else:
                    obj = SarvamCallRecord.objects.create(
                        interaction_id=iid,
                        **defaults
                    )
                    created = True
                    print(f"✅ [AUTO-PERSIST] Saved new call to DB: {iid} | {candidate_name} | {clean_phone}")

                if obj.transcript and (not obj.summary or not isinstance(obj.summary, dict) or not obj.summary.get("call_summary")):
                    try:
                        from conversations.services.call_summarizer import process_and_save_call_record_summary
                        process_and_save_call_record_summary(obj.id, async_mode=False)
                    except Exception:
                        pass
            except Exception as ex:
                print(f"⚠️ [AUTO-PERSIST] Failed for {iid}: {ex}")
    finally:
        close_old_connections()


@api_view(["GET"])
def sarvam_leads_data(request, agent_slug=None):
    """
    Fetches real-time Sarvam AI Agent interactions, applicant leads, screening metrics, and audio links.
    Merges local database records (triggered calls & webhooks) with Sarvam Analytics API.
    Scoped per agent when agent_slug is provided.
    """
    import os
    import requests as http_requests
    from datetime import datetime, timedelta
    from conversations.models import SarvamCallRecord, SarvamAgent, calculate_billed_seconds
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService

    # Resolve which sarvam agent to use
    slug = agent_slug or request.GET.get("agent")
    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)

    sarvam_agent = None
    if slug:
        sarvam_agent = allowed_agent_objs.filter(slug=slug).first()
        if not sarvam_agent and not is_superuser:
            return Response({"error": "Access denied for requested agent."}, status=403)
    if not sarvam_agent:
        sarvam_agent = allowed_agent_objs.first()

    if not sarvam_agent and not is_superuser:
        return Response({"total": 0, "stats": {}, "leads": []}, status=200)

    # Use agent credentials (or fall back to env)
    if sarvam_agent:
        org_id = sarvam_agent.org_id
        workspace_id = sarvam_agent.workspace_id
        app_id = sarvam_agent.app_id
        api_key = sarvam_agent.api_key
    else:
        org_id = os.getenv("SARVAM_ORG_ID", "01a03cbf-1bf4-70f0-995f-854d6d2dd105")
        workspace_id = os.getenv("SARVAM_WORKSPACE_ID", "01a03cbf-1bfb-770a-bb91-06baeec9d28e")
        app_id = os.getenv("SARVAM_AGENT_ID", "iiiEM---Rec-136dc7be-adb6")
        api_key = os.getenv("SARVAM_AGENT_API_KEY", "sk_samvaad_9oozxe0h_jqecMJbqT5yaD6gvE4fLPRlO")

    days_back = int(request.GET.get("days", 30))
    now = datetime.utcnow()
    start_dt = (now - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00Z")
    end_dt = now.strftime("%Y-%m-%dT23:59:59Z")

    sarvam_url = f"https://apps.sarvam.ai/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/interactions"
    headers = {"X-API-Key": api_key}
    params = {"start_datetime": start_dt, "end_datetime": end_dt, "limit": 100}

    from django.core.cache import cache
    cache_key = f"sarvam_analytics_{app_id}_{days_back}"
    force_sync = request.GET.get("sync") == "1"
    remote_items = None if force_sync else cache.get(cache_key)

    if remote_items is None:
        remote_items = []
        try:
            res = http_requests.get(sarvam_url, headers=headers, params=params, timeout=8)
            if res.status_code == 200 and res.content:
                remote_items = res.json().get("items", [])
                cache.set(cache_key, remote_items, timeout=45)
        except Exception as e:
            print(f"⚠️ [SARVAM ANALYTICS API FETCH WARNING]: {e}")
            remote_items = cache.get(cache_key) or []

    processed_leads = []
    seen_ids = set()

    # Pre-load all phone numbers & interaction_ids from OTHER agents' records.
    if sarvam_agent:
        other_agent_records = SarvamCallRecord.objects.exclude(sarvam_agent=sarvam_agent)
    else:
        other_agent_records = SarvamCallRecord.objects.none()

    for other_r in other_agent_records.values_list("phone_number", "interaction_id"):
        phone_raw, iid = other_r
        if phone_raw:
            clean_p = "".join(filter(str.isdigit, str(phone_raw)))
            if len(clean_p) >= 10:
                seen_ids.add(clean_p[-10:])
        if iid:
            seen_ids.add(iid)

    # Filter local records scoped strictly to this agent (or user's allowed agents)
    if sarvam_agent:
        agent_qs = SarvamCallRecord.objects.filter(sarvam_agent=sarvam_agent)
    elif is_superuser:
        agent_qs = SarvamCallRecord.objects.all()
    else:
        agent_qs = SarvamCallRecord.objects.filter(sarvam_agent__in=allowed_agent_objs)

    # Sub-User Scoping:
    # A sub-user (created by an owner account without admin/manage_team permission)
    # can strictly see ONLY their own activity (calls they triggered, their campaigns, or matching their assigned store(s)).
    # Main users (account owners, superusers, team admins) can see all activity across all sub-users.
    user_prof = getattr(request.user, 'profile', None)
    user_p = getattr(user_prof, 'custom_permissions', {}) if user_prof else {}
    is_subuser = bool(
        request.user.is_authenticated and
        not getattr(request.user, 'is_superuser', False) and
        user_prof and user_prof.created_by and
        not user_p.get("is_admin") and
        not user_p.get("can_manage_team")
    )

    if is_subuser:
        from django.db.models import Q
        raw_st = user_p.get("assigned_stores", [])
        if isinstance(raw_st, str) and raw_st.strip():
            assigned_st_list = [s.strip().lower() for s in raw_st.split(",") if s.strip()]
        elif isinstance(raw_st, list) and raw_st:
            assigned_st_list = [str(s).strip().lower() for s in raw_st if str(s).strip()]
        else:
            assigned_st_list = []

        subuser_q = Q(created_by=request.user) | Q(campaign__created_by=request.user)
        if assigned_st_list:
            store_q = Q()
            for st in assigned_st_list:
                store_q |= Q(summary__icontains=st)
                store_q |= Q(applied_position__icontains=st)
                store_q |= Q(call_type__icontains=st)
            subuser_q |= store_q

        agent_qs = agent_qs.filter(subuser_q)

    # ── Strict Filter: 
    # 1. Unique Excel Uploaded Contacts (deduplicated per campaign & phone: counts each uploaded number once, keeping latest retry outcome)
    # 2. Inbound Customer Calls
    # 3. Dashboard Single Calls (manual calls placed from the dashboard dialer)
    # Excludes: React website triggers ('React Outbound Call'), CRM webhooks ('Webhook: ...'), and duplicate retry slots!
    from django.db.models import Q
    source_filter = (request.GET.get("source") or "").strip().lower()
    if source_filter != "all":
        import re
        from collections import defaultdict

        # 1. Inbound customer calls
        inbound_ids = set(agent_qs.filter(call_type__icontains="inbound").values_list("id", flat=True))

        # 2. Dashboard single calls (manual calls triggered from dashboard)
        single_dashboard_ids = set(agent_qs.filter(
            Q(call_type__in=["Outbound Call", "Live Call", "Test Call", "Dashboard Single Call"]) |
            (Q(campaign__isnull=True) & Q(call_type="Outbound Call"))
        ).values_list("id", flat=True))

        # 3. Excel uploaded campaign calls: show ALL call attempts (Stage 1, Stage 2, Stage 3) on dashboard
        camp_all_ids = set(
            agent_qs.filter(
                Q(campaign__isnull=False) |
                Q(call_type__icontains="campaign") |
                Q(call_type__icontains="excel")
            ).values_list("id", flat=True)
        )

        # Merge allowed records
        allowed_call_ids = inbound_ids | single_dashboard_ids | camp_all_ids
        agent_qs = agent_qs.filter(id__in=allowed_call_ids)

    search_q = (request.GET.get("search") or "").strip()
    status_q = (request.GET.get("status") or "").strip().upper()
    date_q = (request.GET.get("date") or "").strip()

    if search_q:
        from django.db.models import Q
        agent_qs = agent_qs.filter(
            Q(candidate_name__icontains=search_q) |
            Q(phone_number__icontains=search_q) |
            Q(applied_position__icontains=search_q) |
            Q(call_type__icontains=search_q)
        )

    # Parse optional date filter
    date_q = (request.GET.get("date") or "").strip()
    target_date = None
    if date_q:
        try:
            from datetime import datetime
            target_date = datetime.strptime(date_q, "%Y-%m-%d").date()
        except Exception:
            target_date = None

    # stats_qs is the base queryset used for summary card metrics
    # When user selects a date, card metrics calculate ONLY that day's leads!
    stats_qs = agent_qs
    if target_date:
        stats_qs = stats_qs.filter(created_at__date=target_date)

    # base_qs is filtered by target_date and status_q for table rows and table pagination
    base_qs = agent_qs
    if target_date:
        base_qs = base_qs.filter(created_at__date=target_date)

    if status_q and status_q != "ALL":
        from django.db.models.functions import Upper
        base_qs = base_qs.annotate(_status_upper=Upper("status"))
        if status_q in ["INTERVIEW", "INTERESTED", "HIGH_INTENT"]:
            base_qs = base_qs.filter(
                _status_upper__in=["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]
            )
        elif status_q == "CALLBACK":
            base_qs = base_qs.filter(_status_upper__in=["CALLBACK", "FOLLOW_UP", "WHATSAPP"])
        elif status_q == "NOT_INTERESTED":
            base_qs = base_qs.filter(
                _status_upper__in=[
                    "NOT_INTERESTED", "DECLINED", "REJECTED",
                    "NO_ANSWER", "MISSED", "MISMATCH", "ROLE_MISMATCH",
                    "BUSY", "FAILED", "CANCELLED", "TIMEOUT", "UNREACHABLE",
                ]
            )
        elif status_q == "MISMATCH":
            base_qs = base_qs.filter(_status_upper__in=["MISMATCH", "ROLE_MISMATCH"])

    total_count = base_qs.count()

    raw_page = request.GET.get("page")
    raw_page_size = str(request.GET.get("page_size") or request.GET.get("limit") or "").strip()
    is_kanban_or_all = raw_page_size.upper() in ["ALL", "1000"] or request.GET.get("view_mode") == "kanban" or request.GET.get("kanban") in ["1", "true", "True"]

    if is_kanban_or_all:
        page = 1
        page_size = 1000
        total_pages = 1
        local_records = base_qs.order_by("-created_at")[:1000]
    else:
        try:
            page = max(int(raw_page or 1), 1)
        except (ValueError, TypeError):
            page = 1

        try:
            page_size = int(raw_page_size or 10)
        except (ValueError, TypeError):
            page_size = 10

        import math
        total_pages = math.ceil(total_count / page_size) if total_count > 0 else 1
        if page > total_pages:
            page = total_pages
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        local_records = base_qs.order_by("-created_at")[start_idx:end_idx]

    resume_map = {}
    try:
        from resume_builder.models import GeneratedResume
        local_rec_ids = [rec_item.id for rec_item in local_records]
        if local_rec_ids:
            for gr in GeneratedResume.objects.filter(call_record_id__in=local_rec_ids).only("call_record_id", "status", "pdf_file", "whatsapp_status"):
                resume_map[gr.call_record_id] = gr
    except Exception:
        resume_map = {}

    for r in local_records:
        # 🟥 FIX: Skip and merge orphaned dummy webhook records with unknown phone number into valid sibling records
        if not r.phone_number or r.phone_number in ["unknown", "N/A", "", "none"]:
            from datetime import timedelta
            t_min = r.created_at - timedelta(minutes=30)
            t_max = r.created_at + timedelta(minutes=30)
            valid_sibling = SarvamCallRecord.objects.filter(
                sarvam_agent=r.sarvam_agent,
                created_at__range=(t_min, t_max)
            ).exclude(id=r.id).exclude(phone_number__in=["unknown", "N/A", "", "none"]).first()
            if valid_sibling:
                update_flds = []
                if r.transcript and not valid_sibling.transcript:
                    valid_sibling.transcript = r.transcript
                    update_flds.append("transcript")
                if r.summary and not valid_sibling.summary:
                    valid_sibling.summary = r.summary
                    update_flds.append("summary")
                if r.audio_url and not valid_sibling.audio_url:
                    valid_sibling.audio_url = r.audio_url
                    update_flds.append("audio_url")
                if r.interaction_id and not valid_sibling.interaction_id:
                    valid_sibling.interaction_id = r.interaction_id
                    update_flds.append("interaction_id")
                if getattr(r, "start_time", None) and not getattr(valid_sibling, "start_time", None):
                    valid_sibling.start_time = r.start_time
                    update_flds.append("start_time")
                if r.duration_seconds and (not valid_sibling.duration_seconds or valid_sibling.duration_seconds < r.duration_seconds):
                    valid_sibling.duration_seconds = r.duration_seconds
                    valid_sibling.billed_seconds = calculate_billed_seconds(r.duration_seconds)
                    update_flds.extend(["duration_seconds", "billed_seconds"])
                if valid_sibling.status in ["DIALING", "PENDING", "NO_ANSWER", "IN_PROGRESS", ""] and r.status:
                    valid_sibling.status = r.status
                    update_flds.append("status")
                if update_flds:
                    valid_sibling.save(update_fields=list(set(update_flds)))
                try:
                    from resume_builder.models import GeneratedResume
                    orphan_resume = GeneratedResume.objects.filter(call_record=r).first()
                    if orphan_resume:
                        if not GeneratedResume.objects.filter(call_record=valid_sibling).exists():
                            orphan_resume.call_record = valid_sibling
                            if not orphan_resume.candidate_phone and valid_sibling.phone_number:
                                orphan_resume.candidate_phone = valid_sibling.phone_number
                            orphan_resume.save(update_fields=["call_record", "candidate_phone"])
                            resume_map[valid_sibling.id] = orphan_resume
                            if orphan_resume.status == "READY" and orphan_resume.whatsapp_status != "SENT":
                                import threading
                                from resume_builder.services.whatsapp_sender import send_resume_whatsapp
                                threading.Thread(target=send_resume_whatsapp, args=(orphan_resume,), daemon=True).start()
                except Exception:
                    pass
                print(f"🧹 [AUTO-CLEANUP]: Merged and deleted orphaned dummy record #{r.id} into valid call #{valid_sibling.id} ({valid_sibling.phone_number})")
                r.delete()
                continue

        # 🟥 FIX: Reset any interaction_id that is a bare UUID (no slash) — it was assigned incorrectly
        if r.interaction_id and "/" not in r.interaction_id:
            r.interaction_id = None
            r.audio_url = None
            r.save(update_fields=["interaction_id", "audio_url"])

        age_sec = (now - r.created_at.replace(tzinfo=None)).total_seconds()

        if not r.interaction_id and r.phone_number and r.phone_number != "unknown":
            matched_item = None
            # Priority 1: Match by attempt_id == job_id (exact unique match for API calls)
            if r.attempt_id:
                for item in remote_items:
                    ijob = item.get("job_id") or item.get("jobId") or item.get("attempt_id") or item.get("attemptId")
                    if ijob and str(ijob).strip() == str(r.attempt_id).strip():
                        matched_item = item
                        break

            # Priority 2: Match by phone number ONLY IF within 15 minutes of record creation
            if not matched_item and not r.attempt_id:
                clean_r_phone = "".join(filter(str.isdigit, str(r.phone_number)))[-10:]
                for item in remote_items:
                    icontact = item.get("user_contact") or item.get("user_phone_number") or item.get("phone_number") or ""
                    clean_item_phone = "".join(filter(str.isdigit, str(icontact)))[-10:]
                    if clean_r_phone and clean_item_phone and clean_r_phone == clean_item_phone:
                        item_start = item.get("start_datetime") or item.get("attempted_at")
                        if item_start:
                            try:
                                from django.utils.dateparse import parse_datetime
                                dt_val = parse_datetime(str(item_start))
                                if dt_val:
                                    diff_sec = abs((r.created_at.replace(tzinfo=None) - dt_val.replace(tzinfo=None)).total_seconds())
                                    if diff_sec <= 900:  # Within 15 minutes
                                        matched_item = item
                                        break
                            except Exception:
                                pass

            if matched_item:
                agent_vars = matched_item.get("agent_variables", {}) or {}
                call_sum = agent_vars.get("call_summary") or {}
                r.interaction_id = matched_item.get("interaction_id")
                
                final_status = call_sum.get("final_status") if isinstance(call_sum, dict) and call_sum.get("final_status") else "COMPLETED"
                r.status = final_status
                
                r.duration_seconds = float(matched_item.get("duration_in_seconds", 0)) or r.duration_seconds
                r.audio_url = matched_item.get("audio_url") or r.audio_url
                
                if isinstance(call_sum, dict) and call_sum:
                    if not r.summary or len(str(r.summary)) < len(str(call_sum)):
                        r.summary = call_sum

                # Extract transcript from matched_item without blocking HTTP call
                if r.interaction_id and not r.transcript:
                    conv_log = matched_item.get("conversation_log") or []
                    if conv_log and isinstance(conv_log, list):
                        r.transcript = "\n\n".join([f"{m.get('role', 'Speaker').upper()}: {m.get('en_text') or m.get('text') or ''}" for m in conv_log])
                        
                r.save()
                print(f"✅ [AUTO-SYNC]: Mapped {r.interaction_id} to call #{r.id} ({r.candidate_name})")
            elif age_sec > 90 and r.status in ["DIALING", "PENDING"]:
                r.status = "NO_ANSWER"
                r.save(update_fields=["status"])

        # Self-heal legacy status mismatches: if DB status is generic or non-uppercase while summary has a concrete status, sync DB status
        raw_db_st = str(r.status or "").strip()
        upper_db_st = raw_db_st.upper()
        if isinstance(r.summary, dict):
            from conversations.services.call_summarizer import extract_sarvam_cdr_status, normalize_sarvam_explicit_status
            target_sync_st = None
            if r.summary.get("status_source") == "sarvam_cdr":
                target_sync_st = normalize_sarvam_explicit_status(r.summary.get("sarvam_status"))
            if not target_sync_st:
                det_st, _, _ = extract_sarvam_cdr_status(r.summary, keys=("lead_status", "user_status", "interest_status"))
                if det_st:
                    target_sync_st = det_st
            if not target_sync_st and upper_db_st in ["", "COMPLETED", "ANSWERED", "GENERAL_INQUIRY", "DIALING", "PENDING"]:
                target_sync_st = normalize_sarvam_explicit_status(r.summary.get("final_status"))
            if target_sync_st and raw_db_st != target_sync_st:
                r.status = target_sync_st
                r.save(update_fields=["status"])
            elif raw_db_st and raw_db_st != upper_db_st:
                r.status = upper_db_st
                r.save(update_fields=["status"])
        elif raw_db_st and raw_db_st != upper_db_st:
            r.status = upper_db_st
            r.save(update_fields=["status"])

        # Auto-enrich unanalyzed record with AI call summary & tags if transcript exists
        if r.transcript and (not isinstance(r.summary, dict) or not r.summary.get("call_summary")):
            try:
                from conversations.services.call_summarizer import process_and_save_call_record_summary
                process_and_save_call_record_summary(r.id, async_mode=True)
            except Exception:
                pass

        # Auto-generate Resume PDF if this agent has Resume Builder enabled and none exists yet
        if r.transcript and r.id not in resume_map:
            try:
                from resume_builder.services.pipeline import process_resume_for_call
                process_resume_for_call(r, async_mode=True)
            except Exception:
                pass

        rec_id = r.interaction_id or r.attempt_id or f"local_{r.id}"
        seen_ids.add(rec_id)
        if r.phone_number:
            seen_ids.add(r.phone_number)

        # Ensure detected_language from summary updates r.language if present
        if isinstance(r.summary, dict) and r.summary.get("detected_language"):
            det_lang = r.summary.get("detected_language")
            if det_lang and det_lang != r.language:
                r.language = det_lang
                r.save(update_fields=["language"])

        # Determine call direction
        c_type_str = str(getattr(r, "call_type", "") or "")
        if "inbound" in c_type_str.lower():
            direction = "inbound"
            call_dir_display = "Inbound Call"
        elif r.campaign or "campaign" in c_type_str.lower():
            direction = "outbound"
            call_dir_display = f"Outbound (Stage {r.campaign_stage})" if r.campaign_stage else "Outbound Campaign"
        else:
            direction = "outbound"
            call_dir_display = "Outbound Call"

        lead_cand_name = r.candidate_name
        if not lead_cand_name or lead_cand_name.lower() in ["candidate", "unknown candidate", "unknown", "none", "null", ""]:
            lead_cand_name = "Customer"

        # On-demand proxy audio URL fallback if audio_url not stored in DB yet
        rec_audio_url = r.audio_url
        if not rec_audio_url and r.interaction_id and "/" in r.interaction_id:
            from urllib.parse import quote
            ag_obj = r.sarvam_agent or sarvam_agent
            org_id = (ag_obj.org_id if ag_obj else "") or os.getenv("SARVAM_ORG_ID", "")
            ws_id = (ag_obj.workspace_id if ag_obj else "") or os.getenv("SARVAM_WORKSPACE_ID", "")
            app_id = (ag_obj.app_id if ag_obj else "") or os.getenv("SARVAM_AGENT_APP_ID", "")
            if org_id and ws_id and app_id:
                analytics_rec_url = f"https://apps.sarvam.ai/api/analytics/v1/{org_id}/{ws_id}/{app_id}/recordings/{r.interaction_id}"
                rec_audio_url = analytics_rec_url

        dt_obj = getattr(r, "start_time", None) or r.created_at
        if dt_obj:
            from django.utils import timezone
            local_dt = timezone.localtime(dt_obj)
            attempted_at_iso = local_dt.isoformat()
            attempted_at_display = local_dt.strftime("%d %b %Y, %I:%M %p")
        else:
            attempted_at_iso = ""
            attempted_at_display = "N/A"

        local_cb = timezone.localtime(r.callback_datetime) if r.callback_datetime else None
        gr_obj = resume_map.get(r.id)
        has_resume = bool(gr_obj and gr_obj.status == "READY" and gr_obj.pdf_file)
        resume_download_url = f"/api/resume/download/{r.id}/" if has_resume else None

        processed_leads.append({
            "id": r.id,
            "interaction_id": rec_id,
            "contact": r.phone_number,
            "candidate_name": lead_cand_name,
            "applied_position": _get_requirement_str(r.summary or {}, r.applied_position),
            "call_type": getattr(r, "call_type", "Live Call") or "Live Call",
            "direction": direction,
            "call_direction_display": call_dir_display,
            "duration_seconds": round(r.duration_seconds, 1),
            "billed_seconds": r.billed_seconds or calculate_billed_seconds(r.duration_seconds),
            "language": r.language or "Hindi",
            "attempted_at": attempted_at_iso,
            "attempted_at_display": attempted_at_display,
            "audio_url": rec_audio_url,
            "has_resume": has_resume,
            "resume_status": gr_obj.status if gr_obj else None,
            "resume_whatsapp_status": gr_obj.whatsapp_status if gr_obj else None,
            "resume_download_url": resume_download_url,
            "final_status": r.status,
            "pipeline_stage": r.effective_pipeline_stage,
            "effective_pipeline_stage": r.effective_pipeline_stage,
            "callback_datetime": r.callback_datetime.isoformat() if r.callback_datetime else None,
            "callback_display": local_cb.strftime("%d %b, %I:%M %p") if local_cb else None,
            "callback_notes": r.callback_notes or "",
            "is_callback_completed": bool(r.is_callback_completed),
            "summary": r.summary or {},
            "transcript": r.transcript or "",
            "campaign_created_by_id": getattr(getattr(r, "campaign", None), "created_by_id", None) or getattr(r, "created_by_id", None),
            "created_by_id": getattr(r, "created_by_id", None),
        })

    # Determine retail agent (agent-level flag, used in both local and remote loops)
    is_retail = bool(sarvam_agent and (sarvam_agent.slug in ["vtech", "samsung"] or "samsung" in sarvam_agent.slug or "samsung" in sarvam_agent.name.lower()))

    def _normalize_phone(raw):
        if not raw:
            return ""
        digits = "".join(filter(str.isdigit, str(raw)))
        return digits[-10:] if len(digits) >= 10 else digits

    local_contacts = set()
    if sarvam_agent:
        local_recs_for_agent = SarvamCallRecord.objects.filter(sarvam_agent=sarvam_agent)
    else:
        local_recs_for_agent = SarvamCallRecord.objects.all()
    for lr in local_recs_for_agent.values_list("phone_number", flat=True):
        norm = _normalize_phone(lr)
        if norm:
            local_contacts.add(norm)

    # Collect remote items that pass the anti-leak filter
    new_remote_to_persist = []

    # Pre-fetch to eliminate N+1 queries in remote items loop
    remote_iids = [it.get("interaction_id") for it in remote_items if it.get("interaction_id")]
    agent_existing_iids = set(
        SarvamCallRecord.objects.filter(sarvam_agent=sarvam_agent, interaction_id__in=remote_iids)
        .values_list("interaction_id", flat=True)
    ) if sarvam_agent and remote_iids else set()

    other_agents_list = list(SarvamAgent.objects.exclude(id=sarvam_agent.id).filter(is_active=True)) if sarvam_agent else []

    for item in remote_items:
        iid = item.get("interaction_id")
        if not iid:
            continue

        raw_phone = item.get("user_phone_number") or item.get("phone_number") or ""
        clean_item_p = _normalize_phone(raw_phone)
        item_user_id = item.get("user_identifier") or ""
        item_agent_p = item.get("agent_phone_number") or ""

        # ANTI-LEAK FILTER: Strictly match remote items to current sarvam_agent
        is_owner = False
        if sarvam_agent:
            if sarvam_agent.agent_phone and item_agent_p and _normalize_phone(sarvam_agent.agent_phone) == _normalize_phone(item_agent_p):
                is_owner = True
            elif sarvam_agent.app_id and item.get("app_id") and sarvam_agent.app_id == item.get("app_id"):
                is_owner = True
            elif iid and iid in agent_existing_iids:
                is_owner = True
            elif clean_item_p and clean_item_p in local_contacts:
                is_owner = True
        elif is_superuser:
            is_owner = True

        # Reject item if it explicitly belongs to another active agent
        if is_owner and sarvam_agent:
            for oa in other_agents_list:
                if oa.agent_phone and item_agent_p and _normalize_phone(oa.agent_phone) == _normalize_phone(item_agent_p):
                    is_owner = False
                    break
                if oa.app_id and item.get("app_id") and oa.app_id == item.get("app_id"):
                    is_owner = False
                    break

        if not is_owner:
            continue

        if iid in seen_ids or (clean_item_p and clean_item_p in seen_ids):
            continue
        seen_ids.add(iid)
        if clean_item_p:
            seen_ids.add(clean_item_p)

        call_summary = item.get("call_summary") or {}
        candidate_name = (
            item.get("user_name")
            or item.get("candidate_name")
            or (call_summary.get("candidate_name") if isinstance(call_summary, dict) else None)
            or (call_summary.get("user_name") if isinstance(call_summary, dict) else None)
            or (call_summary.get("customer_name") if isinstance(call_summary, dict) else None)
            or "Customer"
        )
        if not candidate_name or candidate_name.lower() in ["candidate", "unknown candidate", "unknown", "none", "null", ""]:
            candidate_name = "Customer"

        contact = item.get("user_phone_number") or item.get("phone_number") or item_user_id or ""
        final_status = item.get("status") or "COMPLETED"

        # Determine remote call direction
        remote_dir = "inbound" if (item.get("direction") == "inbound" or not item.get("attempt_id")) else "outbound"
        remote_dir_display = "Inbound Call" if remote_dir == "inbound" else "Outbound Call"

        remote_dur = float(item.get("duration_in_seconds", 0))
        # Queue for DB persistence
        new_remote_to_persist.append((item, call_summary, candidate_name, final_status, clean_item_p))

    # Trigger background auto-persist (uses module-level _persist_remote_items)
    if new_remote_to_persist:
        import threading
        t = threading.Thread(
            target=_persist_remote_items,
            args=(new_remote_to_persist, sarvam_agent),
            daemon=True
        )
        t.start()

    from django.db.models import Count
    status_counts = list(stats_qs.values("status").annotate(cnt=Count("id")))
    total_stat_calls = sum(sc["cnt"] for sc in status_counts)
    stats = {
        "total_calls": total_stat_calls,
        "interview_scheduled": 0,
        "high_intent": 0,
        "callback_required": 0,
        "not_interested": 0,
        "role_mismatch": 0,
        "completed": 0,
        "incomplete": 0
    }
    for sc in status_counts:
        st_val = (sc["status"] or "").upper().strip()
        cnt = sc["cnt"]
        if st_val in ["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
            stats["interview_scheduled"] += cnt
            stats["high_intent"] += cnt
        elif st_val in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
            stats["callback_required"] += cnt
        elif st_val in ["NOT_INTERESTED", "DECLINED", "REJECTED", "NO_ANSWER", "MISSED", "BUSY", "FAILED", "CANCELLED", "TIMEOUT", "UNREACHABLE"]:
            stats["not_interested"] += cnt
        elif st_val in ["MISMATCH", "ROLE_MISMATCH"]:
            stats["role_mismatch"] += cnt
            stats["not_interested"] += cnt
        else:
            stats["completed"] += cnt

    for lead in processed_leads:
        final_st = classify_sarvam_lead_status(
            lead.get("final_status"),
            lead.get("summary"),
            lead.get("transcript"),
            lead.get("duration_seconds")
        )
        lead["final_status"] = final_st
        # Keep Kanban effective_pipeline_stage consistent with classified row badge when not manually overridden
        if (lead.get("pipeline_stage") or "NEW").upper().strip() == "NEW":
            if final_st == "INTERVIEW":
                lead["effective_pipeline_stage"] = "INTERESTED"
            elif final_st == "CALLBACK":
                lead["effective_pipeline_stage"] = "CALLBACK"
            elif final_st in ["NOT_INTERESTED", "MISMATCH"]:
                lead["effective_pipeline_stage"] = "LOST"

    agent_minutes_info = {
        "allocated_minutes": sarvam_agent.allocated_minutes if sarvam_agent else 5000.0,
        "used_minutes": sarvam_agent.total_used_minutes if sarvam_agent else 0.0,
        "remaining_minutes": sarvam_agent.remaining_minutes if sarvam_agent else 5000.0,
        "is_exhausted": sarvam_agent.is_minutes_exhausted if sarvam_agent else False,
        "usage_percentage": sarvam_agent.usage_percentage if sarvam_agent else 0.0,
    }

    from django.utils import timezone
    now_dt = timezone.now()
    today_start = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = now_dt.replace(hour=23, minute=59, second=59, microsecond=999999)

    callbacks_base = stats_qs.filter(callback_datetime__isnull=False)
    callback_stats = {
        "pending": callbacks_base.filter(is_callback_completed=False).count(),
        "today": callbacks_base.filter(is_callback_completed=False, callback_datetime__range=(today_start, today_end)).count(),
        "overdue": callbacks_base.filter(is_callback_completed=False, callback_datetime__lt=now_dt).count(),
        "completed": callbacks_base.filter(is_callback_completed=True).count(),
    }

    pipeline_counts = {
        "ALL": stats_qs.count(),
        "NEW": 0,
        "INTERESTED": 0,
        "CALLBACK": 0,
        "CONVERTED": 0,
        "LOST": 0,
    }
    for rec_row in stats_qs.values("pipeline_stage", "status"):
        stg = (rec_row.get("pipeline_stage") or "").upper().strip()
        st_call = (rec_row.get("status") or "").upper().strip()
        if stg in pipeline_counts and stg != "NEW":
            pipeline_counts[stg] += 1
        elif st_call in ["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
            pipeline_counts["INTERESTED"] += 1
        elif st_call in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
            pipeline_counts["CALLBACK"] += 1
        elif st_call in ["CONVERTED", "WON", "ENROLLED"]:
            pipeline_counts["CONVERTED"] += 1
        elif st_call in ["NOT_INTERESTED", "DECLINED", "REJECTED", "MISMATCH", "ROLE_MISMATCH"]:
            pipeline_counts["LOST"] += 1
        else:
            pipeline_counts["NEW"] += 1

    # Daily activity trend & active calendar dates (always calculated across the agent's full timeline)
    from django.db.models.functions import TruncDate
    from django.db.models import Count
    daily_recs = agent_qs.annotate(day=TruncDate('created_at')).values('day', 'status').annotate(total=Count('id')).order_by('day')
    day_map = {}
    for item in daily_recs:
        day_val = item.get('day')
        if not day_val:
            continue
        d_str = day_val.strftime('%Y-%m-%d')
        if d_str not in day_map:
            day_map[d_str] = {
                "date": d_str,
                "display_date": day_val.strftime('%d %b'),
                "total": 0,
                "interested": 0,
                "callback": 0,
                "not_interested": 0
            }
        cnt = item.get('total') or 0
        day_map[d_str]["total"] += cnt
        st = (item.get('status') or "").upper()
        if st in ["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
            day_map[d_str]["interested"] += cnt
        elif st in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
            day_map[d_str]["callback"] += cnt
        elif st in ["NOT_INTERESTED", "NO_ANSWER", "MISSED", "MISMATCH", "BUSY", "FAILED", "DECLINED", "REJECTED"]:
            day_map[d_str]["not_interested"] += cnt
        else:
            day_map[d_str]["not_interested"] += cnt

    daily_trend = list(day_map.values())
    active_dates = list(day_map.keys())
    daily_counts = {k: v.get("total", 0) for k, v in day_map.items()}
    daily_inquiries = daily_counts

    return Response({
        "total": total_count,
        "total_unfiltered": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "stats": stats,
        "daily_inquiries": daily_inquiries,
        "pipeline_counts": pipeline_counts,
        "callback_stats": callback_stats,
        "agent_minutes": agent_minutes_info,
        "daily_trend": daily_trend,
        "active_dates": active_dates,
        "daily_counts": daily_counts,
        "selected_date": date_q,
        "leads": processed_leads,
        "agent_name": sarvam_agent.name if sarvam_agent else "Sarvam AI Agent",
        "agent_slug": sarvam_agent.slug if sarvam_agent else "default",
        "agent_phone": sarvam_agent.agent_phone if sarvam_agent else ""
    }, status=200)



@api_view(["GET"])
def sarvam_leads_export_api(request, agent_slug=None):
    """
    Exports filtered leads from the Sarvam Voice Dashboard to an Excel (.xlsx) file.
    Supports dynamic filtering:
      - status: ALL, INTERVIEW (Interested), CALLBACK, NOT_INTERESTED, MISMATCH
      - date: YYYY-MM-DD (selected day from Activity Calendar)
      - days: 7, 30, 90
      - search: string matching candidate name, phone, requirement
    Includes only: Unique Excel uploaded contacts (latest attempt), Inbound calls, Dashboard single calls.
    Excludes: React website calls, CRM webhooks, duplicate retry slot attempts.
    GET /api/sarvam/leads/export/ or /api/sarvam/<slug:agent_slug>/leads/export/
    """
    import os
    import re
    import io
    from datetime import datetime, timedelta
    from collections import defaultdict
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from django.http import HttpResponse
    from django.utils import timezone
    from django.db.models import Q
    from conversations.models import SarvamCallRecord, SarvamAgent

    slug = agent_slug or request.GET.get("agent")
    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)

    sarvam_agent = None
    if slug:
        sarvam_agent = allowed_agent_objs.filter(slug=slug).first()
        if not sarvam_agent and not is_superuser:
            return Response({"error": "Access denied for requested agent."}, status=403)
    if not sarvam_agent:
        sarvam_agent = allowed_agent_objs.first()

    if sarvam_agent:
        agent_qs = SarvamCallRecord.objects.filter(sarvam_agent=sarvam_agent)
    elif is_superuser:
        agent_qs = SarvamCallRecord.objects.all()
    else:
        agent_qs = SarvamCallRecord.objects.filter(sarvam_agent__in=allowed_agent_objs)

    # Sub-User Scoping
    user_prof = getattr(request.user, 'profile', None)
    user_p = getattr(user_prof, 'custom_permissions', {}) if user_prof else {}
    is_subuser = bool(
        request.user.is_authenticated and
        not getattr(request.user, 'is_superuser', False) and
        user_prof and user_prof.created_by and
        not user_p.get("is_admin") and
        not user_p.get("can_manage_team")
    )

    if is_subuser:
        raw_st = user_p.get("assigned_stores", [])
        if isinstance(raw_st, str) and raw_st.strip():
            assigned_st_list = [s.strip().lower() for s in raw_st.split(",") if s.strip()]
        elif isinstance(raw_st, list) and raw_st:
            assigned_st_list = [str(s).strip().lower() for s in raw_st if str(s).strip()]
        else:
            assigned_st_list = []

        subuser_q = Q(created_by=request.user) | Q(campaign__created_by=request.user)
        if assigned_st_list:
            store_q = Q()
            for st in assigned_st_list:
                store_q |= Q(summary__icontains=st)
                store_q |= Q(applied_position__icontains=st)
                store_q |= Q(call_type__icontains=st)
            subuser_q |= store_q

        agent_qs = agent_qs.filter(subuser_q)

    # Optional source filter: only restrict if explicitly requested, otherwise export all agent leads
    source_filter = (request.GET.get("source") or "").strip().lower()
    if source_filter == "inbound":
        agent_qs = agent_qs.filter(call_type__icontains="inbound")
    elif source_filter == "campaign":
        agent_qs = agent_qs.filter(
            Q(campaign__isnull=False) | Q(call_type__icontains="campaign") | Q(call_type__icontains="excel")
        )

    # Search filter
    search_q = (request.GET.get("search") or "").strip()
    if search_q:
        agent_qs = agent_qs.filter(
            Q(candidate_name__icontains=search_q) |
            Q(phone_number__icontains=search_q) |
            Q(applied_position__icontains=search_q) |
            Q(call_type__icontains=search_q)
        )

    # Date filter (Activity calendar) — matches sarvam_leads_data() so all visible dashboard leads export
    date_q = (request.GET.get("date") or "").strip()
    target_date = None
    if date_q:
        try:
            target_date = datetime.strptime(date_q, "%Y-%m-%d").date()
            agent_qs = agent_qs.filter(created_at__date=target_date)
        except Exception:
            pass

    # Status filter (case-insensitive for PostgreSQL)
    status_q = (request.GET.get("status") or "").strip().upper()
    if status_q and status_q != "ALL":
        from django.db.models.functions import Upper
        agent_qs = agent_qs.annotate(_status_upper=Upper("status"))
        if status_q in ["INTERVIEW", "INTERESTED", "HIGH_INTENT"]:
            agent_qs = agent_qs.filter(_status_upper__in=["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"])
        elif status_q in ["CALLBACK", "FOLLOW_UP"]:
            agent_qs = agent_qs.filter(_status_upper__in=["CALLBACK", "FOLLOW_UP", "WHATSAPP"])
        elif status_q in ["NOT_INTERESTED", "MISSED", "DROPPED"]:
            agent_qs = agent_qs.filter(_status_upper__in=["NOT_INTERESTED", "NO_ANSWER", "MISSED", "MISMATCH", "BUSY", "FAILED", "CANCELLED", "TIMEOUT", "DECLINED", "REJECTED", "UNREACHABLE"])
        elif status_q == "MISMATCH":
            agent_qs = agent_qs.filter(_status_upper__in=["MISMATCH", "ROLE_MISMATCH"])

    records = list(agent_qs.order_by("-created_at"))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Voice Leads"

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_left_wrap = Alignment(horizontal="left", vertical="center", wrap_text=True)

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    headers = [
        "S.No",
        "Customer Name",
        "Phone Number",
        "Requirement / Key Details",
        "Call Outcome / Status",
        "Call Type / Direction",
        "Duration",
        "Date & Time",
        "Scheduled Callback",
        "Preferred Store / Location",
        "AI Call Summary",
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center
        cell.border = thin_border

    ws.row_dimensions[1].height = 28

    for idx, r in enumerate(records, start=1):
        cand_name = r.candidate_name
        if not cand_name or cand_name.lower() in ["candidate", "unknown candidate", "unknown", "none", "null", ""]:
            cand_name = "Customer"

        req_str = _get_requirement_str(r.summary or {}, r.applied_position)

        st_classified = classify_sarvam_lead_status(r.status, r.summary, r.transcript, r.duration_seconds)
        if st_classified == "INTERVIEW":
            status_label = "Interested / High Intent"
        elif st_classified == "CALLBACK":
            status_label = "Callback Requested"
        elif st_classified == "NOT_INTERESTED":
            status_label = "Not Interested"
        elif st_classified == "NO_ANSWER":
            status_label = "Missed / No Answer"
        elif st_classified == "MISMATCH":
            status_label = "Requirements Mismatch"
        else:
            status_label = "Completed"

        c_type_str = str(getattr(r, "call_type", "") or "")
        if "inbound" in c_type_str.lower():
            direction_display = "Inbound Call"
        elif r.campaign or "campaign" in c_type_str.lower():
            direction_display = f"Outbound (Stage {r.campaign_stage})" if r.campaign_stage else "Outbound Campaign"
        else:
            direction_display = "Outbound Call"

        dur_sec = round(float(r.duration_seconds or 0))
        dur_display = f"{dur_sec // 60}m {dur_sec % 60}s" if dur_sec >= 60 else f"{dur_sec}s"

        dt_obj = getattr(r, "start_time", None) or r.created_at
        dt_display = timezone.localtime(dt_obj).strftime("%d %b %Y, %I:%M %p") if dt_obj else "N/A"

        cb_display = "N/A"
        if r.callback_datetime:
            local_cb = timezone.localtime(r.callback_datetime)
            cb_display = local_cb.strftime("%d %b %Y, %I:%M %p")
            if r.callback_notes:
                cb_display += f" - {r.callback_notes}"

        pref_store = "N/A"
        if isinstance(r.summary, dict):
            for k in ["preferred_store", "recommended_store", "store_name", "store_location", "store", "dealership_name", "customer_area", "area", "location", "city"]:
                v = r.summary.get(k)
                if v and str(v).strip() and str(v).strip().lower() not in ["none", "null", "unknown", "n/a", ""]:
                    pref_store = str(v).strip()
                    break

        call_summary = "No summary available"
        if isinstance(r.summary, dict):
            cs = r.summary.get("call_summary") or r.summary.get("summary") or r.summary.get("key_discussion")
            if cs and str(cs).strip():
                call_summary = str(cs).strip()
        if call_summary == "No summary available" and r.transcript:
            t = str(r.transcript).strip()
            call_summary = (t[:297] + "...") if len(t) > 300 else t

        row = [
            idx,
            cand_name,
            r.phone_number or "N/A",
            req_str or "N/A",
            status_label,
            direction_display,
            dur_display,
            dt_display,
            cb_display,
            pref_store,
            call_summary,
        ]
        ws.append(row)

        curr_row = idx + 1
        ws.row_dimensions[curr_row].height = 24
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=curr_row, column=col_num)
            cell.border = thin_border
            if col_num in [2, 3, 4, 9, 10]:
                cell.alignment = align_left
            elif col_num == 11:
                cell.alignment = align_left_wrap
            else:
                cell.alignment = align_center

            # Status column highlight
            if col_num == 5:
                if st_classified == "INTERVIEW":
                    cell.fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
                    cell.font = Font(color="166534", bold=True)
                elif st_classified == "CALLBACK":
                    cell.fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
                    cell.font = Font(color="92400E", bold=True)
                elif st_classified in ["NOT_INTERESTED", "NO_ANSWER"]:
                    cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                    cell.font = Font(color="991B1B", bold=True)
                elif st_classified == "MISMATCH":
                    cell.fill = PatternFill(start_color="F3E8FF", end_color="F3E8FF", fill_type="solid")
                    cell.font = Font(color="6B21A8", bold=True)
                else:
                    cell.fill = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
                    cell.font = Font(color="1E40AF", bold=True)

    ws.column_dimensions['A'].width = 8   # S.No
    ws.column_dimensions['B'].width = 20  # Customer Name
    ws.column_dimensions['C'].width = 16  # Phone Number
    ws.column_dimensions['D'].width = 24  # Requirement / Key Details
    ws.column_dimensions['E'].width = 25  # Call Outcome / Status
    ws.column_dimensions['F'].width = 20  # Call Type / Direction
    ws.column_dimensions['G'].width = 14  # Duration
    ws.column_dimensions['H'].width = 22  # Date & Time
    ws.column_dimensions['I'].width = 24  # Scheduled Callback
    ws.column_dimensions['J'].width = 22  # Preferred Store / Location
    ws.column_dimensions['K'].width = 50  # AI Call Summary

    agent_tag = (sarvam_agent.name if sarvam_agent else "Voice_Agent").replace(" ", "_")
    agent_tag = re.sub(r'[^a-zA-Z0-9_\-]', '', agent_tag)

    status_suffix = "All_Inquiries"
    if status_q in ["INTERVIEW", "INTERESTED", "HIGH_INTENT"]:
        status_suffix = "Interested_High_Intent"
    elif status_q in ["CALLBACK", "FOLLOW_UP"]:
        status_suffix = "Callback_Requested"
    elif status_q in ["NOT_INTERESTED", "MISSED", "DROPPED"]:
        status_suffix = "Not_Interested_Missed"
    elif status_q == "MISMATCH":
        status_suffix = "Requirements_Mismatch"

    date_tag = date_q if date_q else timezone.localtime(timezone.now()).strftime("%Y%m%d")
    filename = f"{agent_tag}_{status_suffix}_{date_tag}.xlsx"

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response



@api_view(["GET"])
def sarvam_transcript_detail(request, interaction_id, agent_slug=None):
    """Fetches transcript for a specific interaction_id.
    Priority: 1) Local DB transcript (from CDR webhook) → 2) Sarvam Analytics API
    Accepts optional agent_slug from per-agent URL routes.
    """
    import os
    import requests
    from urllib.parse import unquote
    from conversations.models import SarvamCallRecord, SarvamAgent
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService

    # Resolve agent for per-agent API calls (used if we fall back to Sarvam API)
    sarvam_agent = None
    if agent_slug:
        sarvam_agent = SarvamAgent.objects.filter(slug=agent_slug, is_active=True).first()
    if not sarvam_agent:
        sarvam_agent = SarvamAgent.objects.filter(is_active=True).first()

    clean_id = unquote(interaction_id).strip()

    rec = SarvamCallRecord.objects.filter(interaction_id=clean_id).first()
    if not rec:
        rec = SarvamCallRecord.objects.filter(attempt_id=clean_id).first()
    if not rec and clean_id.startswith("local_"):
        try:
            local_pk = int(clean_id.replace("local_", ""))
            rec = SarvamCallRecord.objects.filter(id=local_pk).first()
        except ValueError:
            pass

    if rec:
        if not rec.interaction_id and rec.attempt_id:
            res = SarvamAgentService.list_interactions()
            for item in res.get("items", []):
                ijob = item.get("job_id") or item.get("jobId") or item.get("attempt_id") or item.get("attemptId")
                if ijob and str(ijob).strip() == str(rec.attempt_id).strip():
                    rec.interaction_id = item.get("interaction_id")
                    rec.audio_url = item.get("audio_url") or rec.audio_url
                    rec.duration_seconds = float(item.get("duration_in_seconds", 0)) or rec.duration_seconds
                    agent_vars = item.get("agent_variables", {}) or {}
                    call_sum = agent_vars.get("call_summary") or {}
                    if isinstance(call_sum, dict) and call_sum.get("final_status"):
                        rec.status = call_sum.get("final_status")
                        rec.summary = call_sum
                    rec.save()
                    break

        # ✅ Priority 1: If transcript already exists in local DB (from CDR webhook), return it immediately
        if rec.transcript:
            raw = rec.transcript
            messages = []
            if isinstance(raw, str) and "\n\n" in raw:
                for line in raw.strip().split("\n\n"):
                    if ": " in line:
                        role_part, _, text_part = line.partition(": ")
                        messages.append({
                            "role": role_part.strip().lower(),
                            "en_text": text_part.strip(),
                            "text": text_part.strip()
                        })
            if messages:
                return Response({"messages": messages, "transcript": raw}, status=200)
            return Response({"transcript": raw, "messages": []}, status=200)

        # Priority 2: Fetch from Sarvam API using this agent's credentials
        if rec.interaction_id and not rec.transcript:
            t_res = SarvamAgentService.fetch_interaction_transcript(
                interaction_id=rec.interaction_id, sarvam_agent=sarvam_agent
            )
            if isinstance(t_res, list):
                rec.transcript = "\n\n".join([f"{t.get('role', 'Speaker').upper()}: {t.get('text', '') or t.get('content', '')}" for t in t_res])
                rec.save(update_fields=["transcript"])
            elif isinstance(t_res, dict):
                if "messages" in t_res:
                    msgs = t_res.get("messages") or []
                    rec.transcript = "\n\n".join([f"{m.get('role', 'Speaker').upper()}: {m.get('content', '') or m.get('text', '')}" for m in msgs])
                else:
                    rec.transcript = t_res.get("transcript") or t_res.get("text") or t_res.get("raw_text") or ""
                rec.save(update_fields=["transcript"])

        if rec.transcript:
            # If AI summary is missing, trigger async enrichment
            if not rec.summary or not isinstance(rec.summary, dict) or not rec.summary.get("call_summary"):
                try:
                    from conversations.services.call_summarizer import process_and_save_call_record_summary
                    process_and_save_call_record_summary(rec.id, async_mode=True)
                except Exception:
                    pass

            raw = rec.transcript
            messages = []
            if isinstance(raw, str) and "\n\n" in raw:
                for line in raw.strip().split("\n\n"):
                    if ": " in line:
                        role_part, _, text_part = line.partition(": ")
                        messages.append({
                            "role": role_part.strip().lower(),
                            "en_text": text_part.strip(),
                            "text": text_part.strip()
                        })
            if messages:
                return Response({"messages": messages, "transcript": raw}, status=200)
            return Response({"transcript": raw, "messages": []}, status=200)

    target_id = rec.interaction_id if (rec and rec.interaction_id) else clean_id
    if "/" in target_id:
        t_res = SarvamAgentService.fetch_interaction_transcript(
            interaction_id=target_id, sarvam_agent=sarvam_agent
        )
        if isinstance(t_res, list):
            messages = [
                {"role": t.get("role", "speaker").lower(), "en_text": t.get("text", "") or t.get("content", ""), "text": t.get("text", "") or t.get("content", "")}
                for t in t_res
            ]
            raw_text = "\n\n".join([f"{t.get('role', 'Speaker').upper()}: {t.get('text', '') or t.get('content', '')}" for t in t_res])
            if rec:
                rec.transcript = raw_text
                rec.save(update_fields=["transcript"])
            return Response({"messages": messages, "transcript": raw_text}, status=200)
        elif isinstance(t_res, dict):
            if "messages" in t_res:
                msgs = t_res.get("messages") or []
                messages = [
                    {"role": m.get("role", "speaker").lower(), "en_text": m.get("content", "") or m.get("text", ""), "text": m.get("content", "") or m.get("text", "")}
                    for m in msgs
                ]
                raw_text = "\n\n".join([f"{m.get('role', 'Speaker').upper()}: {m.get('content', '') or m.get('text', '')}" for m in msgs])
                if rec:
                    rec.transcript = raw_text
                    rec.save(update_fields=["transcript"])
                return Response({"messages": messages, "transcript": raw_text}, status=200)
            return Response(t_res, status=200)

    return Response({"transcript": "Transcript not available for this session yet.", "messages": []}, status=200)


@api_view(["POST"])
def sarvam_update_lead_stage_api(request, interaction_id=None, agent_slug=None):
    """
    Updates the pipeline stage of a lead (Kanban drag-and-drop / stage selector).
    Stages: NEW, INTERESTED, CALLBACK, CONVERTED, LOST
    """
    from urllib.parse import unquote
    from conversations.models import SarvamCallRecord
    stage = (request.data.get("stage") or "").upper().strip()
    if stage == "CLOSED":
        stage = "LOST"
    valid_stages = ["NEW", "INTERESTED", "CALLBACK", "CONVERTED", "LOST"]
    if stage not in valid_stages:
        return Response({"error": f"Invalid stage. Allowed: {valid_stages}"}, status=400)

    raw_id = interaction_id or request.data.get("interaction_id") or request.data.get("id")
    if not raw_id:
        return Response({"error": "interaction_id or id is required"}, status=400)

    clean_id = unquote(str(raw_id)).strip()
    record = None
    if clean_id.isdigit():
        record = SarvamCallRecord.objects.filter(id=int(clean_id)).first()
    if not record:
        record = SarvamCallRecord.objects.filter(interaction_id=clean_id).first()
    if not record and clean_id.startswith("local_"):
        try:
            record = SarvamCallRecord.objects.filter(id=int(clean_id.replace("local_", ""))).first()
        except ValueError:
            pass
    if not record:
        record = SarvamCallRecord.objects.filter(attempt_id=clean_id).first()

    if not record:
        return Response({"error": "Lead record not found in database"}, status=404)

    record.pipeline_stage = stage
    record.save(update_fields=["pipeline_stage", "updated_at"])

    return Response({
        "status": "success",
        "message": f"Lead moved to {stage}",
        "stage": stage,
        "effective_pipeline_stage": record.effective_pipeline_stage,
        "record_id": record.id
    }, status=200)


@api_view(["POST"])
def sarvam_schedule_callback_api(request, interaction_id=None, agent_slug=None):
    """
    Schedules or updates a callback and follow-up notes for a lead.
    Accepts:
      - callback_datetime: ISO string or None/empty
      - callback_notes: string
      - is_callback_completed: bool
      - stage: optional (e.g. 'CALLBACK' or 'CONVERTED')
    """
    from urllib.parse import unquote
    from django.utils.dateparse import parse_datetime
    from django.utils import timezone
    from conversations.models import SarvamCallRecord

    raw_id = interaction_id or request.data.get("interaction_id") or request.data.get("id")
    if not raw_id:
        return Response({"error": "interaction_id or id is required"}, status=400)

    clean_id = unquote(str(raw_id)).strip()
    record = None
    if clean_id.isdigit():
        record = SarvamCallRecord.objects.filter(id=int(clean_id)).first()
    if not record:
        record = SarvamCallRecord.objects.filter(interaction_id=clean_id).first()
    if not record and clean_id.startswith("local_"):
        try:
            record = SarvamCallRecord.objects.filter(id=int(clean_id.replace("local_", ""))).first()
        except ValueError:
            pass
    if not record:
        record = SarvamCallRecord.objects.filter(attempt_id=clean_id).first()

    if not record:
        return Response({"error": "Lead record not found in database"}, status=404)

    raw_dt = request.data.get("callback_datetime")
    notes = request.data.get("callback_notes")
    is_completed = request.data.get("is_callback_completed")
    stage = (request.data.get("stage") or "").upper().strip()

    update_fields = ["updated_at"]

    if raw_dt is not None:
        if str(raw_dt).strip():
            dt_obj = parse_datetime(str(raw_dt).strip())
            record.callback_datetime = dt_obj
            record.is_callback_completed = False
            if not stage:
                record.pipeline_stage = "CALLBACK"
                update_fields.append("pipeline_stage")
        else:
            record.callback_datetime = None
        update_fields.append("callback_datetime")

    if notes is not None:
        record.callback_notes = str(notes).strip()
        update_fields.append("callback_notes")

    if is_completed is not None:
        record.is_callback_completed = bool(is_completed)
        update_fields.append("is_callback_completed")

    if stage and stage in ["NEW", "INTERESTED", "CALLBACK", "CONVERTED", "LOST"]:
        record.pipeline_stage = stage
        if "pipeline_stage" not in update_fields:
            update_fields.append("pipeline_stage")

    record.save(update_fields=list(set(update_fields)))
    local_cb = timezone.localtime(record.callback_datetime) if record.callback_datetime else None

    return Response({
        "status": "success",
        "message": "Callback details saved successfully",
        "record_id": record.id,
        "callback_datetime": record.callback_datetime.isoformat() if record.callback_datetime else None,
        "callback_display": local_cb.strftime("%d %b, %I:%M %p") if local_cb else None,
        "callback_notes": record.callback_notes,
        "is_callback_completed": record.is_callback_completed,
        "pipeline_stage": record.pipeline_stage,
        "effective_pipeline_stage": record.effective_pipeline_stage,
    }, status=200)


@api_view(["GET"])
def sarvam_callbacks_list_api(request, agent_slug=None):
    """
    Returns filtered callbacks for the follow-up management drawer / modal.
    Filters: today, upcoming, overdue, completed, all
    """
    from django.utils import timezone
    from conversations.models import SarvamCallRecord

    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)
    slug = agent_slug or request.GET.get("agent")
    sarvam_agent = None
    if slug:
        sarvam_agent = allowed_agent_objs.filter(slug=slug).first()
    if not sarvam_agent and not is_superuser:
        sarvam_agent = allowed_agent_objs.first()

    qs = SarvamCallRecord.objects.filter(callback_datetime__isnull=False)
    if sarvam_agent:
        qs = qs.filter(sarvam_agent=sarvam_agent)
    elif not is_superuser:
        qs = qs.filter(sarvam_agent__in=allowed_agent_objs)

    filter_type = (request.GET.get("filter") or "pending").lower().strip()
    now_dt = timezone.now()
    today_start = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = now_dt.replace(hour=23, minute=59, second=59, microsecond=999999)

    if filter_type == "today":
        qs = qs.filter(is_callback_completed=False, callback_datetime__range=(today_start, today_end)).order_by("callback_datetime")
    elif filter_type == "overdue":
        qs = qs.filter(is_callback_completed=False, callback_datetime__lt=now_dt).order_by("callback_datetime")
    elif filter_type == "upcoming":
        qs = qs.filter(is_callback_completed=False, callback_datetime__gt=now_dt).order_by("callback_datetime")
    elif filter_type == "completed":
        qs = qs.filter(is_callback_completed=True).order_by("-updated_at")
    else: # all pending
        qs = qs.filter(is_callback_completed=False).order_by("callback_datetime")

    items = []
    for r in qs[:100]:
        local_cb = timezone.localtime(r.callback_datetime)
        is_overdue = (not r.is_callback_completed) and (r.callback_datetime < now_dt)
        is_today = today_start <= local_cb <= today_end
        items.append({
            "id": r.id,
            "interaction_id": r.interaction_id or f"local_{r.id}",
            "candidate_name": r.candidate_name,
            "phone_number": r.phone_number,
            "applied_position": r.applied_position,
            "status": r.status,
            "pipeline_stage": r.pipeline_stage or "CALLBACK",
            "effective_pipeline_stage": r.effective_pipeline_stage,
            "callback_datetime": r.callback_datetime.isoformat(),
            "callback_display": local_cb.strftime("%d %b %Y, %I:%M %p"),
            "callback_notes": r.callback_notes,
            "is_callback_completed": r.is_callback_completed,
            "is_overdue": is_overdue,
            "is_today": is_today,
            "audio_url": r.audio_url or "",
            "summary": r.summary or {},
        })

    return Response({
        "status": "success",
        "filter": filter_type,
        "count": len(items),
        "callbacks": items
    }, status=200)


@api_view(["POST"])
def sarvam_trigger_call_api(request, agent_slug=None):
    """Triggers an outbound call directly from the Sarvam AI Agent dashboard."""
    import os
    from conversations.models import SarvamCallRecord, SarvamAgent, SystemMaintenanceConfig

    # Maintenance Check: Block single call triggering during maintenance
    m_config = SystemMaintenanceConfig.get_config()
    if m_config.is_active:
        return Response({
            "error": m_config.message,
            "maintenance_active": True
        }, status=503)

    data = request.data or {}
    phone_number = data.get("phone_number") or data.get("phone")
    candidate_name = data.get("candidate_name") or data.get("name") or "Candidate"
    language = data.get("language") or data.get("langauge") or data.get("lang") or data.get("locale") or None

    # Resolve which sarvam agent to use
    slug = agent_slug or data.get("agent_slug")
    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)

    sarvam_agent = None
    if slug:
        sarvam_agent = allowed_agent_objs.filter(slug=slug).first()
        if not sarvam_agent and not is_superuser:
            return Response({"error": "Access denied for requested agent."}, status=403)
    if not sarvam_agent:
        sarvam_agent = allowed_agent_objs.first()

    if not sarvam_agent and not is_superuser:
        return Response({"error": "No assigned Sarvam agent found for this account."}, status=400)

    if not phone_number:
        return Response({"error": "Phone number is required"}, status=400)

    if sarvam_agent and getattr(sarvam_agent, "is_minutes_exhausted", False):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "error": "Call minutes limit is over for this agent. To continue service, please add minutes.",
            "message": "Call minutes limit is over for this agent. To continue service, please add minutes.",
            "remaining_minutes": 0,
        }, status=400)

    extra_vars = {}
    if isinstance(data, dict):
        reserved_keys = [
            "phone_number", "phone", "candidate_name", "name", "user_name", "full_name",
            "language", "langauge", "lang", "locale", "agent_slug", "agent", "agent_id", "agent_phone", "id"
        ]
        for k, v in data.items():
            if str(k).strip() not in reserved_keys:
                if v is not None and str(v).strip() != "":
                    extra_vars[str(k).strip()] = str(v).strip()

        if "car_model" not in extra_vars:
            car_candidate = (
                data.get("car_model")
                or data.get("car_name")
                or data.get("model")
                or data.get("car")
                or data.get("vehicle")
                or data.get("product")
                or data.get("requirement")
            )
            if car_candidate and str(car_candidate).strip() != "":
                extra_vars["car_model"] = str(car_candidate).strip()

    from conversations.services.kylas_sarvam_bridge import SarvamAgentService
    result = SarvamAgentService.trigger_outbound_call(
        phone_number=str(phone_number),
        lead_id=0,
        customer_name=candidate_name,
        language=language,
        sarvam_agent=sarvam_agent,
        extra_variables=extra_vars,
    )

    if isinstance(result, dict) and (result.get("code") == "MINUTES_EXHAUSTED" or result.get("status") == "error"):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "error": result.get("error") or "Call minutes limit is over for this agent. To continue service, please add minutes.",
            "message": result.get("message") or "Call minutes limit is over for this agent. To continue service, please add minutes.",
            "remaining_minutes": 0,
        }, status=400)

    attempt_id = result.get("attempt_id") if isinstance(result, dict) else None

    initial_summary = {}
    user_prof = getattr(request.user, 'profile', None)
    user_p = getattr(user_prof, 'custom_permissions', {}) if user_prof else {}
    raw_st = user_p.get("assigned_stores", [])
    if isinstance(raw_st, str) and raw_st.strip():
        assigned_st_list = [s.strip() for s in raw_st.split(",") if s.strip()]
    elif isinstance(raw_st, list) and raw_st:
        assigned_st_list = [str(s).strip() for s in raw_st if str(s).strip()]
    else:
        assigned_st_list = []
    if assigned_st_list:
        initial_summary["recommended_store"] = assigned_st_list[0]
        initial_summary["store"] = assigned_st_list[0]

    product_val = extra_vars.get("car_model") or extra_vars.get("product") or extra_vars.get("requirement") or "General Inquiry"

    rec = SarvamCallRecord.objects.create(
        sarvam_agent=sarvam_agent,
        attempt_id=attempt_id,
        phone_number=str(phone_number),
        candidate_name=candidate_name,
        language=language or "hi-IN",
        status="DIALING",
        call_type="Outbound Call",
        applied_position=product_val,
        summary=initial_summary,
        created_by=request.user if (request.user and request.user.is_authenticated) else None,
    )
    agent_label = sarvam_agent.name if sarvam_agent else "default"
    print(f"✅ [SARVAM OUTBOUND TRIGGERED]: Agent='{agent_label}' | Record #{rec.id} for {phone_number} (Attempt: {attempt_id})")

    agent_phone = sarvam_agent.agent_phone if sarvam_agent else os.getenv("SARVAM_AGENT_PHONE_NUMBER", "+917971414121")

    return Response({
        "status": "success",
        "message": f"Outbound call triggered to {phone_number} from Agent line ({agent_phone})",
        "agent_phone_number": agent_phone,
        "agent": agent_label,
        "trigger_result": result
    }, status=200)


@csrf_exempt
@api_view(["POST", "OPTIONS"])
@permission_classes([AllowAny])
def public_trigger_sarvam_call_api(request, agent_slug=None):
    """
    Public REST API endpoint for React / Frontend Web Widget integration.
    Allows end users to trigger an instant outbound call from a specific Sarvam Voice Agent.
    
    URL Patterns:
      POST /api/public/trigger-call/
      POST /api/sarvam/public/trigger-call/
      POST /api/sarvam/<slug:agent_slug>/public-call/
    """
    import os
    from conversations.models import SarvamCallRecord, SarvamAgent
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService

    data = request.data or {}
    phone_number = data.get("phone_number") or data.get("phone")
    candidate_name = data.get("candidate_name") or data.get("name") or data.get("user_name") or "Customer"
    language = data.get("language") or data.get("langauge") or data.get("lang") or data.get("locale") or None

    # Resolve agent by agent_id (preferred), slug, or agent_phone
    agent_id = data.get("agent_id") or data.get("id")
    slug = agent_slug or data.get("agent_slug") or data.get("agent")
    agent_phone_param = data.get("agent_phone")

    sarvam_agent = None
    if agent_id:
        try:
            sarvam_agent = SarvamAgent.objects.filter(id=int(agent_id), is_active=True).first()
        except (ValueError, TypeError):
            pass
    if not sarvam_agent and slug:
        sarvam_agent = SarvamAgent.objects.filter(slug=slug, is_active=True).first()
    if not sarvam_agent and agent_phone_param:
        clean_ap = "".join(filter(str.isdigit, str(agent_phone_param)))[-10:]
        if clean_ap:
            sarvam_agent = SarvamAgent.objects.filter(agent_phone__icontains=clean_ap, is_active=True).first()

    if not sarvam_agent:
        sarvam_agent = SarvamAgent.objects.filter(is_active=True).order_by("id").first()

    if not sarvam_agent:
        return Response({
            "status": "error",
            "message": "No active Sarvam voice agent found on the backend."
        }, status=400)

    if not phone_number:
        return Response({
            "status": "error",
            "message": "phone_number parameter is required."
        }, status=400)

    if getattr(sarvam_agent, "is_minutes_exhausted", False):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "message": f"Call minutes limit is exhausted for voice agent '{sarvam_agent.name}'. Please top up minutes.",
            "remaining_minutes": 0,
        }, status=400)

    # Collect custom agent prompt variables (e.g. car_model, city, user_name, etc.)
    extra_vars = {}
    if isinstance(data, dict):
        reserved_keys = [
            "phone_number", "phone", "candidate_name", "name", "user_name", "full_name",
            "language", "langauge", "lang", "locale", "agent_slug", "agent", "agent_id", "agent_phone", "id"
        ]
        for k, v in data.items():
            if str(k).strip() not in reserved_keys:
                if v is not None and str(v).strip() != "":
                    extra_vars[str(k).strip()] = str(v).strip()

        if "car_model" not in extra_vars:
            car_candidate = (
                data.get("car_model")
                or data.get("car_name")
                or data.get("model")
                or data.get("car")
                or data.get("vehicle")
                or data.get("product")
                or data.get("requirement")
            )
            if car_candidate and str(car_candidate).strip() != "":
                extra_vars["car_model"] = str(car_candidate).strip()

    result = SarvamAgentService.trigger_outbound_call(
        phone_number=str(phone_number),
        lead_id=0,
        customer_name=candidate_name,
        language=language,
        sarvam_agent=sarvam_agent,
        extra_variables=extra_vars,
    )

    if isinstance(result, dict) and (result.get("code") == "MINUTES_EXHAUSTED" or result.get("status") == "error"):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "message": result.get("error") or result.get("message") or "Call minutes limit is over for this agent.",
            "remaining_minutes": 0,
        }, status=400)

    attempt_id = result.get("attempt_id") if isinstance(result, dict) else None

    rec = SarvamCallRecord.objects.create(
        sarvam_agent=sarvam_agent,
        attempt_id=attempt_id,
        phone_number=str(phone_number),
        candidate_name=candidate_name,
        language=language or "hi-IN",
        status="DIALING",
        call_type="React Outbound Call",
    )

    agent_phone = sarvam_agent.agent_phone if sarvam_agent else os.getenv("SARVAM_AGENT_PHONE_NUMBER", "+917971414121")

    print(f"✅ [REACT PUBLIC CALL TRIGGERED]: Agent='{sarvam_agent.name}' ({agent_phone}) -> Customer={phone_number} ({candidate_name}) | Record #{rec.id}")

    return Response({
        "status": "success",
        "message": f"Outbound call initiated to {phone_number} from {sarvam_agent.name} line ({agent_phone})",
        "call_record_id": rec.id,
        "attempt_id": attempt_id,
        "agent": {
            "id": sarvam_agent.id,
            "name": sarvam_agent.name,
            "slug": sarvam_agent.slug,
            "agent_phone": agent_phone,
        },
        "customer": {
            "phone_number": str(phone_number),
            "name": candidate_name,
            "language": language
        }
    }, status=200)


@csrf_exempt
@api_view(["GET"])
@permission_classes([AllowAny])
def public_list_sarvam_agents_api(request):
    """
    Public REST API endpoint returning active Sarvam Voice Agents for React frontend dropdowns.
    URL Pattern: GET /api/public/agents/
    """
    from conversations.models import SarvamAgent
    agents = []
    for a in SarvamAgent.objects.filter(is_active=True).order_by("name"):
        agents.append({
            "id": a.id,
            "name": a.name,
            "slug": a.slug,
            "agent_phone": a.agent_phone,
            "description": a.description or "Sarvam Voice AI Assistant",
            "is_exhausted": a.is_minutes_exhausted,
        })
    return Response({"status": "success", "total": len(agents), "agents": agents}, status=200)


@csrf_exempt
@api_view(["POST"])
def sarvam_sync_from_api(request, agent_slug=None):
    """
    Syncs ALL call data from Sarvam AI Analytics API into the local dashboard.
    POST /api/sarvam/<slug>/leads/sync/ or /api/sarvam/leads/sync/
    Optional body: {"days": 30, "agent_slug": "raahi-iiiem"}
    """
    try:
        from conversations.models import SarvamAgent
        days = int((request.data or {}).get("days", 30))
        days = max(1, min(days, 90))

        # Resolve agent
        slug = agent_slug or (request.data or {}).get("agent_slug")
        sarvam_agent = None
        if slug:
            sarvam_agent = SarvamAgent.objects.filter(slug=slug, is_active=True).first()
        if not sarvam_agent:
            sarvam_agent = SarvamAgent.objects.filter(is_active=True).first()

        from conversations.services.kylas_sarvam_bridge import SarvamAgentService
        agent_label = sarvam_agent.name if sarvam_agent else "default"
        print(f"\n🔄 [SARVAM SYNC API] Syncing last {days} days for agent '{agent_label}'...")
        result = SarvamAgentService.sync_all_interactions(days=days, sarvam_agent=sarvam_agent)
        print(f"✅ [SARVAM SYNC API DONE]: {result}")
        return Response({
            "status": "success",
            "message": f"Sync complete for last {days} days (agent: {agent_label})",
            **result
        }, status=200)
    except Exception as e:
        print(f"❌ [SARVAM SYNC API ERROR]: {e}")
        return Response({"status": "error", "message": str(e)}, status=500)


@api_view(["GET"])
def sarvam_user_agents_api(request):
    """
    Returns the list of Sarvam AI agents accessible by the current authenticated user.
    If ?all=true or user is admin/superuser, returns all Sarvam agents (including inactive).
    If the user has specifically assigned Sarvam agents in UserProfile, returns those.
    """
    from conversations.models import SarvamAgent, SarvamAgentMinuteAdjustment
    from django.utils import timezone as dj_tz

    user = request.user if request.user.is_authenticated else None
    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)
    fetch_all = (request.GET.get("all") in ["true", "1"]) and is_superuser

    assigned = []
    agent_qs = SarvamAgent.objects.filter(is_active=True) if fetch_all else allowed_agent_objs
    agents_list = list(agent_qs.order_by("name"))
    agent_ids = [a.id for a in agents_list]

    # Single query: fetch latest minute update and total update count per agent
    latest_adj_by_agent = {}
    adj_count_by_agent = {}
    if agent_ids:
        for adj in (
            SarvamAgentMinuteAdjustment.objects.filter(agent_id__in=agent_ids)
            .select_related("adjusted_by")
            .order_by("-created_at", "-id")
        ):
            adj_count_by_agent[adj.agent_id] = adj_count_by_agent.get(adj.agent_id, 0) + 1
            if adj.agent_id not in latest_adj_by_agent:
                local_dt = dj_tz.localtime(adj.created_at) if adj.created_at else None
                latest_adj_by_agent[adj.agent_id] = {
                    "id": adj.id,
                    "action": adj.action,
                    "minutes_amount": adj.minutes_amount,
                    "previous_allocated_minutes": adj.previous_allocated_minutes,
                    "new_allocated_minutes": adj.new_allocated_minutes,
                    "adjusted_by": adj.adjusted_by.username if adj.adjusted_by else "Admin",
                    "note": adj.note or "",
                    "created_at": local_dt.isoformat() if local_dt else None,
                    "date_display": local_dt.strftime("%d %b %Y") if local_dt else "",
                    "time_display": local_dt.strftime("%I:%M %p") if local_dt else "",
                    "datetime_display": local_dt.strftime("%d %b %Y, %I:%M %p") if local_dt else "",
                }

    for a in agents_list:
        assigned.append({
            "id": a.id,
            "name": a.name,
            "slug": a.slug,
            "agent_phone": a.agent_phone,
            "description": a.description or "Outbound Calling & Screening",
            "allocated_minutes": a.allocated_minutes,
            "used_minutes": a.total_used_minutes,
            "remaining_minutes": a.remaining_minutes,
            "is_exhausted": a.is_minutes_exhausted,
            "is_active": a.is_active,
            "type": "sarvam",
            "last_minute_update": latest_adj_by_agent.get(a.id),
            "minute_updates_count": adj_count_by_agent.get(a.id, 0),
        })

    return Response({
        "status": "success",
        "total": len(assigned),
        "agents": assigned
    }, status=200)


def _sync_lead_call_outcome(lead, stage_num, sarvam_agent):
    """
    Accurately evaluates whether a lead's call attempt was ANSWERED or MISSED.
    1. Checks local SarvamCallRecord (updated in real-time by webhook).
    2. If still pending, queries remote Sarvam Analytics API with STRICT attempt_id match.
    3. If matching by proximity, enforces that:
       - The interaction started AFTER call_rec.created_at - 20s.
       - The interaction is NOT already attached to another SarvamCallRecord.
    4. Categorizes calls as ANSWERED only if duration >= 3s and not in MISSED statuses.
    Returns True for Answered/Picked Up, False for Missed.
    """
    from datetime import datetime, timezone as dt_tz, timedelta
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService
    from conversations.models import SarvamCallRecord

    # If lead was already verified as ANSWERED by incoming CDR webhook, never downgrade
    try:
        lead.refresh_from_db()
        stage_status = getattr(lead, f"stage_{stage_num}_status", None)
        if stage_status == "ANSWERED" or lead.final_status == "ANSWERED":
            return True
    except Exception:
        pass

    call_rec = None
    if stage_num == 1:
        call_rec = lead.stage_1_call
    elif stage_num == 2:
        call_rec = lead.stage_2_call
    elif stage_num == 3:
        call_rec = lead.stage_3_call

    if not call_rec:
        return False

    call_rec.refresh_from_db()
    status_upper = str(call_rec.status or "").upper()

    MISSED_STATUSES = {
        "NO_ANSWER", "BUSY", "FAILED", "UNREACHABLE", "CANCELLED", "MISSED",
        "QUEUED", "DIALING", "UNANSWERED", "REJECTED", "NOT_ANSWERED", "TIMEOUT", "IN_PROGRESS", "PENDING", ""
    }
    ANSWERED_STATUSES = {
        "ANSWERED", "COMPLETED", "INTERESTED", "HIGH_INTENT", "NOT_INTERESTED", "CALLBACK", "CALL_DISCONNECTED",
        "GENERAL_INQUIRY", "MISMATCH"
    }

    has_tx = bool(call_rec.transcript and len(str(call_rec.transcript).strip()) > 2)
    has_real_sum = False
    if isinstance(call_rec.summary, dict):
        if (
            call_rec.summary.get("call_summary")
            or call_rec.summary.get("tags")
            or str(call_rec.summary.get("final_status") or "").upper() in ANSWERED_STATUSES
        ):
            has_real_sum = True

    # If the local webhook/record already confirmed this call was answered (or has AI summary/tags/transcript/2s+ talk),
    # return True immediately and NEVER let a stale/incomplete Analytics API item overwrite it to NO_ANSWER.
    if (
        has_real_sum
        or (status_upper in ANSWERED_STATUSES and (call_rec.duration_seconds > 0 or has_tx))
        or (call_rec.duration_seconds >= 2.0 and status_upper not in MISSED_STATUSES)
        or (has_tx and status_upper not in MISSED_STATUSES)
    ):
        return True

    # Try matching with remote Sarvam Analytics API to fetch exact telecom duration and recording
    try:
        from datetime import timedelta
        from django.utils import timezone
        start_filter = (timezone.now() - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
        res = SarvamAgentService.list_interactions(start_datetime=start_filter, sarvam_agent=sarvam_agent)
        remote_items = res.get("items", []) if isinstance(res, dict) else []
        clean_rec_p = "".join(filter(str.isdigit, str(call_rec.phone_number)))[-10:]

        matched_item = None
        # Rule 1: Match by exact interaction_id if already known
        if call_rec.interaction_id:
            for item in remote_items:
                item_iid = item.get("interaction_id") or item.get("id")
                if item_iid and (item_iid == call_rec.interaction_id or str(item_iid).endswith(str(call_rec.interaction_id).split("/")[-1])):
                    matched_item = item
                    break

        # Rule 2: Match by exact attempt_id / job_id
        if not matched_item and call_rec.attempt_id:
            for item in remote_items:
                ijob = item.get("job_id") or item.get("jobId") or item.get("attempt_id") or item.get("attemptId")
                if ijob and str(ijob).strip() == str(call_rec.attempt_id).strip():
                    matched_item = item
                    break

        # Rule 3: Proximity match by phone number within 15 minutes AFTER call creation (never past campaigns)
        if not matched_item and clean_rec_p:
            for item in remote_items:
                item_iid = item.get("interaction_id") or item.get("id")
                if item_iid and SarvamCallRecord.objects.filter(interaction_id=item_iid).exclude(id=call_rec.id).exists():
                    continue

                icontact = item.get("user_contact") or item.get("user_phone_number") or item.get("phone_number") or ""
                clean_item_p = "".join(filter(str.isdigit, str(icontact)))[-10:]
                if clean_rec_p == clean_item_p:
                    item_start = item.get("start_datetime") or item.get("attempted_at")
                    if item_start:
                        try:
                            from django.utils.dateparse import parse_datetime
                            dt_val = parse_datetime(str(item_start))
                            if dt_val:
                                if dt_val.tzinfo is None:
                                    dt_val = timezone.make_aware(dt_val, timezone.utc)
                                sec_diff = (dt_val - call_rec.created_at).total_seconds()
                                if -20 <= sec_diff <= 900:
                                    matched_item = item
                                    break
                        except Exception:
                            pass

        if matched_item:
            dur = float(matched_item.get("duration_in_seconds") or 0)
            if dur > (call_rec.duration_seconds or 0.0):
                call_rec.duration_seconds = dur
            call_rec.interaction_id = matched_item.get("interaction_id") or call_rec.interaction_id
            call_rec.audio_url = matched_item.get("audio_url") or call_rec.audio_url
            agent_vars = matched_item.get("agent_variables", {}) or {}
            call_sum = agent_vars.get("call_summary") or {}

            remote_status = str(matched_item.get("status") or (call_sum.get("final_status") if isinstance(call_sum, dict) else "") or "").upper()
            if dur >= 3.0 or remote_status in ANSWERED_STATUSES or call_rec.duration_seconds >= 3.0:
                call_rec.status = remote_status if remote_status in ANSWERED_STATUSES else (status_upper if status_upper in ANSWERED_STATUSES else "COMPLETED")
            elif status_upper not in ANSWERED_STATUSES and not has_tx and not has_real_sum:
                call_rec.status = remote_status if remote_status in {"NO_ANSWER", "BUSY", "FAILED", "UNREACHABLE", "CANCELLED", "MISSED", "REJECTED", "NOT_ANSWERED", "TIMEOUT"} else "NO_ANSWER"
                call_rec.duration_seconds = 0.0

            if isinstance(call_sum, dict) and call_sum and not has_real_sum:
                call_rec.summary = call_sum
            call_rec.save()
    except Exception as e:
        print(f"⚠️ [SARVAM OUTCOME SYNC WARNING]: {e}")

    # Re-evaluate
    call_rec.refresh_from_db()
    status_upper = str(call_rec.status or "").upper()
    has_tx = bool(call_rec.transcript and len(str(call_rec.transcript).strip()) > 2)
    has_real_sum = False
    if isinstance(call_rec.summary, dict):
        if (
            call_rec.summary.get("call_summary")
            or call_rec.summary.get("tags")
            or str(call_rec.summary.get("final_status") or "").upper() in ANSWERED_STATUSES
        ):
            has_real_sum = True

    # If the local webhook/record already confirmed this call was answered (or has AI summary/tags/transcript/2s+ talk),
    # return True immediately and NEVER let a stale/incomplete Analytics API item overwrite it to NO_ANSWER.
    if (
        has_real_sum
        or (status_upper in ANSWERED_STATUSES and (call_rec.duration_seconds > 0 or has_tx))
        or (call_rec.duration_seconds >= 2.0 and status_upper not in MISSED_STATUSES)
        or (has_tx and status_upper not in MISSED_STATUSES)
    ):
        return True

    has_user_speech = False
    if call_rec.transcript:
        tr_lower = str(call_rec.transcript).lower()
        if "user:" in tr_lower or "customer:" in tr_lower or "speaker:" in tr_lower:
            has_user_speech = True

    carrier_missed = {"BUSY", "FAILED", "UNREACHABLE", "REJECTED", "CANCELLED", "TIMEOUT"}
    if has_real_sum or \
       has_user_speech or \
       (call_rec.duration_seconds >= 8.0 and status_upper not in carrier_missed) or \
       (call_rec.duration_seconds >= 2.0 and status_upper not in MISSED_STATUSES) or \
       (status_upper in ANSWERED_STATUSES and call_rec.duration_seconds > 0) or \
       (has_tx and status_upper not in MISSED_STATUSES):
        return True

    # Mark as NO_ANSWER if still unsettled or 0s duration without transcript
    if status_upper in ["DIALING", "PENDING", "IN_PROGRESS", ""]:
        call_rec.status = "NO_ANSWER"
        call_rec.duration_seconds = 0.0
        call_rec.billed_seconds = 0
        call_rec.save(update_fields=["status", "duration_seconds", "billed_seconds"])

    return False


def _run_multi_stage_campaign(campaign_id):
    """
    Background worker orchestrating the 3-Stage Campaign Lifecycle:
      - Stage 1: Dispatches Main Batch (all candidate leads).
      - Settle & Sync: Identifies leads that were missed/unanswered.
      - Stage 2: Dispatches Auto-Retry #1 for missed leads only.
      - Settle & Sync: Identifies still-missed leads.
      - Stage 3: Dispatches Auto-Retry #2 (Final Retry) for still-missed leads.
      - Settle & Sync: Marks final outcomes (Answered vs Missed All 3 Retries).
      - Sets campaign status to COMPLETED.
    """
    import time
    from django.db import close_old_connections
    from conversations.models import SarvamCampaign, SarvamCampaignLead, SarvamCallRecord
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService

    # Release any DB connection inherited from the parent thread.
    # Background threads must not hold connections across long sleeps or they
    # exhaust Azure PostgreSQL's max_connections limit.
    close_old_connections()

    MISSED_STATUSES = {
        "NO_ANSWER", "BUSY", "FAILED", "UNREACHABLE", "CANCELLED", "MISSED",
        "QUEUED", "DIALING", "UNANSWERED", "REJECTED", "NOT_ANSWERED", "TIMEOUT", "IN_PROGRESS", "PENDING"
    }

    try:
        campaign = SarvamCampaign.objects.get(id=campaign_id)
    except SarvamCampaign.DoesNotExist:
        print(f"❌ [CAMPAIGN WORKER]: Campaign #{campaign_id} not found.")
        return

    agent = campaign.sarvam_agent
    delay = max(2, min(campaign.delay_seconds if campaign.delay_seconds else 10, 60))
    agent_label = agent.name if agent else "default"

    print(f"\n🚀 [CAMPAIGN #{campaign.id} STARTED]: '{campaign.name}' | Total Leads: {campaign.total_leads} | Agent: {agent_label}")

    def _poll_stage_settlement(stage_leads, stage_num):
        """Polls until calls finish ringing or webhooks arrive (up to max timeout)."""
        max_wait = min(180, max(30, len(stage_leads) * 15))
        elapsed = 0
        poll_interval = 3
        print(f"⏳ [STAGE {stage_num} SETTLING]: Polling for call completions (max {max_wait}s)...")
        while elapsed < max_wait:
            time.sleep(poll_interval)
            elapsed += poll_interval
            close_old_connections()
            all_done = True
            for lead in stage_leads:
                try:
                    lead.refresh_from_db()
                    if getattr(lead, f"stage_{stage_num}_status") == "ANSWERED" or lead.final_status == "ANSWERED":
                        continue
                except Exception:
                    pass
                rec = getattr(lead, f"stage_{stage_num}_call", None)
                if rec:
                    try:
                        rec.refresh_from_db()
                        if rec.status in ["DIALING", "PENDING", "IN_PROGRESS"]:
                            all_done = False
                            break
                    except Exception:
                        pass
            if all_done and elapsed >= 6:
                print(f"✅ [STAGE {stage_num} SETTLED]: All {len(stage_leads)} calls completed after {elapsed}s.")
                break

    def _wait_stage_cooldown(wait_seconds=900, next_stage_name="Retry #1", waiting_status=None):
        """Waits for cooldown (15 min) while remaining responsive to campaign cancellation."""
        if waiting_status:
            campaign.status = waiting_status
            campaign.save(update_fields=["status"])
        mins = wait_seconds // 60
        print(f"\n⏳ [CAMPAIGN #{campaign.id} COOLDOWN]: Waiting {mins} minutes ({wait_seconds}s) before starting {next_stage_name}...")
        elapsed = 0
        poll_sec = 2
        while elapsed < wait_seconds:
            time.sleep(poll_sec)
            elapsed += poll_sec
            # Close stale DB connections before querying — prevents holding a
            # connection open across the cooldown sleep.
            close_old_connections()
            campaign.refresh_from_db()
            if campaign.status == "CANCELLED":
                print(f"🛑 [CAMPAIGN #{campaign.id}]: Cancelled by user during {mins}-minute cooldown before {next_stage_name}.")
                close_old_connections()
                return False
            if elapsed % 60 == 0 or elapsed == wait_seconds:
                remaining = max(0, wait_seconds - elapsed)
                rem_mins = remaining // 60
                rem_sec = remaining % 60
                print(f"⏳ [CAMPAIGN #{campaign.id}]: {rem_mins}m {rem_sec}s remaining in {mins}-minute cooldown before {next_stage_name} starts...")
                close_old_connections()  # Explicitly release between log intervals
        close_old_connections()
        return True

    # ==========================================
    # STAGE 1: MAIN CAMPAIGN
    # ==========================================
    campaign.status = "RUNNING_MAIN"
    campaign.current_stage = 1
    campaign.save(update_fields=["status", "current_stage"])

    all_leads = list(campaign.leads.all().order_by("id"))
    print(f"📞 [STAGE 1 - MAIN]: Dispatching {len(all_leads)} calls (Delay: {delay}s)...")

    for lead in all_leads:
        campaign.refresh_from_db()
        if campaign.status == "CANCELLED":
            print(f"🛑 [CAMPAIGN #{campaign.id}]: Cancelled by user during Stage 1.")
            return

        if agent and getattr(agent, "is_minutes_exhausted", False):
            print(f"🛑 [CAMPAIGN #{campaign.id}]: Halted because agent '{agent.name}' call minutes limit is exhausted.")
            campaign.status = "CANCELLED"
            campaign.save(update_fields=["status"])
            return

        try:
            call_rec = SarvamCallRecord.objects.create(
                sarvam_agent=agent,
                campaign=campaign,
                campaign_stage=1,
                created_by=campaign.created_by,
                phone_number=lead.phone_number,
                candidate_name=lead.candidate_name,
                applied_position=lead.applied_position,
                status="DIALING",
                call_type=f"Campaign #{campaign.id}: Main (Stage 1)",
                summary={}
            )
            lead.stage_1_call = call_rec
            lead.last_call_record = call_rec
            lead.total_attempts = 1
            lead.stage_1_status = "PENDING"
            lead.save()

            extra_vars_combined = {}
            if hasattr(lead, "extra_variables") and isinstance(lead.extra_variables, dict):
                extra_vars_combined.update(lead.extra_variables)
            if hasattr(lead, "extra_data") and isinstance(lead.extra_data, dict):
                extra_vars_combined.update(lead.extra_data)

            res = SarvamAgentService.trigger_outbound_call(
                phone_number=lead.phone_number,
                lead_id=call_rec.id,
                customer_name=lead.candidate_name,
                language=getattr(lead, "language", None),
                extra_variables=extra_vars_combined,
                sarvam_agent=agent,
                campaign_id=campaign.id,
            )
            attempt_id = res.get("attempt_id") if isinstance(res, dict) else None
            if attempt_id:
                call_rec.attempt_id = attempt_id
                call_rec.save(update_fields=["attempt_id"])
                print(f"  ✅ [STAGE 1 CALL]: #{call_rec.id} -> {lead.phone_number} ({lead.candidate_name}) | Attempt: {attempt_id}")
            else:
                print(f"  ⚠️ [STAGE 1 CALL WARN]: {lead.phone_number} -> {res}")
        except Exception as ex:
            print(f"  ❌ [STAGE 1 ERROR]: {lead.phone_number} -> {ex}")

        time.sleep(delay)

    # Allow Stage 1 calls to finish and sync
    _poll_stage_settlement(all_leads, 1)

    s1_answered = 0
    s1_missed = 0
    for lead in all_leads:
        lead.refresh_from_db()
        if lead.stage_1_status == "ANSWERED" or lead.final_status == "ANSWERED":
            s1_answered += 1
            continue

        answered = _sync_lead_call_outcome(lead, 1, agent)
        if answered:
            lead.stage_1_status = "ANSWERED"
            lead.stage_2_status = "SKIPPED"
            lead.stage_3_status = "SKIPPED"
            lead.final_status = "ANSWERED"
            s1_answered += 1
        else:
            lead.stage_1_status = "MISSED"
            lead.final_status = "IN_PROGRESS"
            s1_missed += 1
        lead.save()

    campaign.stage_1_dispatched = len(all_leads)
    campaign.stage_1_answered = s1_answered
    campaign.stage_1_missed = s1_missed
    campaign.answered_count = s1_answered
    campaign.missed_count = s1_missed
    campaign.save()
    print(f"📊 [STAGE 1 RESULTS]: Answered: {s1_answered} | Missed: {s1_missed}")

    # ==========================================
    # STAGE 2: RETRY #1 (For Missed Calls)
    # ==========================================
    missed_s1_leads = list(campaign.leads.filter(stage_1_status="MISSED").exclude(final_status="ANSWERED").order_by("id"))
    if not missed_s1_leads:
        print(f"🎉 [CAMPAIGN #{campaign.id} COMPLETED]: All leads answered in Stage 1!")
        campaign.status = "COMPLETED"
        campaign.current_stage = 4
        campaign.save()
        return

    # Cooldown 15 minutes before Stage 2
    if not _wait_stage_cooldown(wait_seconds=900, next_stage_name="Stage 2 (Retry #1)", waiting_status="WAITING_RETRY_1"):
        return

    # Re-sync and verify Stage 1 outcomes after cooldown (in case webhooks or calls finished during 15-minute cooldown)
    print(f"\n🔍 [STAGE 2 PRE-CHECK]: Re-evaluating Stage 1 outcomes after 15-minute cooldown...")
    for lead in all_leads:
        lead.refresh_from_db()
        if lead.stage_1_status != "ANSWERED":
            if _sync_lead_call_outcome(lead, 1, agent):
                lead.stage_1_status = "ANSWERED"
                lead.stage_2_status = "SKIPPED"
                lead.stage_3_status = "SKIPPED"
                lead.final_status = "ANSWERED"
                lead.save()
                print(f"  ✅ [STAGE 1 RE-SYNC]: Lead {lead.phone_number} ({lead.candidate_name}) verified as ANSWERED.")

    campaign.stage_1_answered = campaign.leads.filter(stage_1_status="ANSWERED").count()
    campaign.stage_1_missed = campaign.leads.filter(stage_1_status="MISSED").count()
    campaign.answered_count = campaign.leads.filter(final_status="ANSWERED").count()
    campaign.missed_count = campaign.leads.filter(stage_1_status="MISSED").count()
    campaign.save()

    missed_s1_leads = list(campaign.leads.filter(stage_1_status="MISSED").exclude(final_status="ANSWERED").order_by("id"))
    if not missed_s1_leads:
        print(f"🎉 [CAMPAIGN #{campaign.id} COMPLETED]: All leads answered after Stage 1!")
        campaign.status = "COMPLETED"
        campaign.current_stage = 4
        campaign.save()
        return

    campaign.status = "RUNNING_RETRY_1"
    campaign.current_stage = 2
    campaign.save(update_fields=["status", "current_stage"])
    print(f"\n🔄 [STAGE 2 - RETRY #1]: Retrying {len(missed_s1_leads)} missed numbers (Delay: {delay}s)...")

    for lead in missed_s1_leads:
        campaign.refresh_from_db()
        if campaign.status == "CANCELLED":
            print(f"🛑 [CAMPAIGN #{campaign.id}]: Cancelled during Stage 2.")
            return

        if agent and getattr(agent, "is_minutes_exhausted", False):
            print(f"🛑 [CAMPAIGN #{campaign.id}]: Halted because agent '{agent.name}' call minutes limit is exhausted.")
            campaign.status = "CANCELLED"
            campaign.save(update_fields=["status"])
            return

        try:
            call_rec = SarvamCallRecord.objects.create(
                sarvam_agent=agent,
                campaign=campaign,
                campaign_stage=2,
                created_by=campaign.created_by,
                phone_number=lead.phone_number,
                candidate_name=lead.candidate_name,
                applied_position=lead.applied_position,
                status="DIALING",
                call_type=f"Campaign #{campaign.id}: Retry #1 (Stage 2)",
                summary={}
            )
            lead.stage_2_call = call_rec
            lead.last_call_record = call_rec
            lead.total_attempts = 2
            lead.stage_2_status = "PENDING"
            lead.save()

            extra_vars_combined = {}
            if hasattr(lead, "extra_variables") and isinstance(lead.extra_variables, dict):
                extra_vars_combined.update(lead.extra_variables)
            if hasattr(lead, "extra_data") and isinstance(lead.extra_data, dict):
                extra_vars_combined.update(lead.extra_data)

            res = SarvamAgentService.trigger_outbound_call(
                phone_number=lead.phone_number,
                lead_id=call_rec.id,
                customer_name=lead.candidate_name,
                language=getattr(lead, "language", None),
                extra_variables=extra_vars_combined,
                sarvam_agent=agent,
                campaign_id=campaign.id,
            )
            attempt_id = res.get("attempt_id") if isinstance(res, dict) else None
            if attempt_id:
                call_rec.attempt_id = attempt_id
                call_rec.save(update_fields=["attempt_id"])
                print(f"  ✅ [STAGE 2 CALL]: #{call_rec.id} -> {lead.phone_number} ({lead.candidate_name}) | Attempt: {attempt_id}")
        except Exception as ex:
            print(f"  ❌ [STAGE 2 ERROR]: {lead.phone_number} -> {ex}")

        time.sleep(delay)

    _poll_stage_settlement(missed_s1_leads, 2)

    s2_answered = 0
    s2_missed = 0
    for lead in missed_s1_leads:
        lead.refresh_from_db()
        if lead.stage_2_status == "ANSWERED" or lead.final_status == "ANSWERED":
            s2_answered += 1
            continue

        answered = _sync_lead_call_outcome(lead, 2, agent)
        if answered:
            lead.stage_2_status = "ANSWERED"
            lead.stage_3_status = "SKIPPED"
            lead.final_status = "ANSWERED"
            s2_answered += 1
        else:
            lead.stage_2_status = "MISSED"
            lead.final_status = "IN_PROGRESS"
            s2_missed += 1
        lead.save()

    campaign.stage_2_dispatched = len(missed_s1_leads)
    campaign.stage_2_answered = s2_answered
    campaign.stage_2_missed = s2_missed
    campaign.answered_count = campaign.leads.filter(final_status="ANSWERED").count()
    campaign.missed_count = s2_missed
    campaign.save()
    print(f"📊 [STAGE 2 RESULTS]: Answered: {s2_answered} | Missed: {s2_missed}")

    # ==========================================
    # STAGE 3: RETRY #2 (Final Retry)
    # ==========================================
    missed_s2_leads = list(campaign.leads.filter(stage_2_status="MISSED").exclude(final_status="ANSWERED").order_by("id"))
    if not missed_s2_leads:
        print(f"🎉 [CAMPAIGN #{campaign.id} COMPLETED]: All remaining leads answered in Stage 2!")
        campaign.status = "COMPLETED"
        campaign.current_stage = 4
        campaign.save()
        return

    # Cooldown 15 minutes before Stage 3
    if not _wait_stage_cooldown(wait_seconds=900, next_stage_name="Stage 3 (Final Retry #2)", waiting_status="WAITING_RETRY_2"):
        return

    # Re-sync and verify Stage 2 outcomes after cooldown
    print(f"\n🔍 [STAGE 3 PRE-CHECK]: Re-evaluating Stage 2 outcomes after 15-minute cooldown...")
    for lead in missed_s1_leads:
        lead.refresh_from_db()
        if lead.stage_2_status != "ANSWERED":
            if _sync_lead_call_outcome(lead, 2, agent):
                lead.stage_2_status = "ANSWERED"
                lead.stage_3_status = "SKIPPED"
                lead.final_status = "ANSWERED"
                lead.save()
                print(f"  ✅ [STAGE 2 RE-SYNC]: Lead {lead.phone_number} ({lead.candidate_name}) verified as ANSWERED.")

    campaign.stage_2_answered = campaign.leads.filter(stage_2_status="ANSWERED").count()
    campaign.stage_2_missed = campaign.leads.filter(stage_2_status="MISSED").count()
    campaign.answered_count = campaign.leads.filter(final_status="ANSWERED").count()
    campaign.missed_count = campaign.leads.filter(stage_2_status="MISSED").count()
    campaign.save()

    missed_s2_leads = list(campaign.leads.filter(stage_2_status="MISSED").exclude(final_status="ANSWERED").order_by("id"))
    if not missed_s2_leads:
        print(f"🎉 [CAMPAIGN #{campaign.id} COMPLETED]: All remaining leads answered after Stage 2!")
        campaign.status = "COMPLETED"
        campaign.current_stage = 4
        campaign.save()
        return

    campaign.status = "RUNNING_RETRY_2"
    campaign.current_stage = 3
    campaign.save(update_fields=["status", "current_stage"])
    print(f"\n🔄 [STAGE 3 - RETRY #2 FINAL]: Retrying {len(missed_s2_leads)} remaining missed numbers (Delay: {delay}s)...")

    for lead in missed_s2_leads:
        campaign.refresh_from_db()
        if campaign.status == "CANCELLED":
            print(f"🛑 [CAMPAIGN #{campaign.id}]: Cancelled during Stage 3.")
            return

        if agent and getattr(agent, "is_minutes_exhausted", False):
            print(f"🛑 [CAMPAIGN #{campaign.id}]: Halted because agent '{agent.name}' call minutes limit is exhausted.")
            campaign.status = "CANCELLED"
            campaign.save(update_fields=["status"])
            return

        try:
            call_rec = SarvamCallRecord.objects.create(
                sarvam_agent=agent,
                campaign=campaign,
                campaign_stage=3,
                created_by=campaign.created_by,
                phone_number=lead.phone_number,
                candidate_name=lead.candidate_name,
                applied_position=lead.applied_position,
                status="DIALING",
                call_type=f"Campaign #{campaign.id}: Final Retry #2 (Stage 3)",
                summary={}
            )
            lead.stage_3_call = call_rec
            lead.last_call_record = call_rec
            lead.total_attempts = 3
            lead.stage_3_status = "PENDING"
            lead.save()

            extra_vars_combined = {}
            if hasattr(lead, "extra_variables") and isinstance(lead.extra_variables, dict):
                extra_vars_combined.update(lead.extra_variables)
            if hasattr(lead, "extra_data") and isinstance(lead.extra_data, dict):
                extra_vars_combined.update(lead.extra_data)

            res = SarvamAgentService.trigger_outbound_call(
                phone_number=lead.phone_number,
                lead_id=call_rec.id,
                customer_name=lead.candidate_name,
                language=getattr(lead, "language", None),
                extra_variables=extra_vars_combined,
                sarvam_agent=agent,
                campaign_id=campaign.id,
            )
            attempt_id = res.get("attempt_id") if isinstance(res, dict) else None
            if attempt_id:
                call_rec.attempt_id = attempt_id
                call_rec.save(update_fields=["attempt_id"])
                print(f"  ✅ [STAGE 3 CALL]: #{call_rec.id} -> {lead.phone_number} ({lead.candidate_name}) | Attempt: {attempt_id}")
        except Exception as ex:
            print(f"  ❌ [STAGE 3 ERROR]: {lead.phone_number} -> {ex}")

        time.sleep(delay)

    _poll_stage_settlement(missed_s2_leads, 3)

    s3_answered = 0
    s3_missed = 0
    for lead in missed_s2_leads:
        answered = _sync_lead_call_outcome(lead, 3, agent)
        if answered:
            lead.stage_3_status = "ANSWERED"
            lead.final_status = "ANSWERED"
            s3_answered += 1
        else:
            lead.stage_3_status = "MISSED"
            lead.final_status = "MISSED_ALL_RETRIES"
            s3_missed += 1
        lead.save()

    campaign.stage_3_dispatched = len(missed_s2_leads)
    campaign.stage_3_answered = s3_answered
    campaign.stage_3_missed = s3_missed
    campaign.answered_count = campaign.leads.filter(final_status="ANSWERED").count()
    campaign.missed_count = campaign.leads.filter(final_status="MISSED_ALL_RETRIES").count()
    campaign.status = "COMPLETED"
    campaign.current_stage = 4
    campaign.save()

    print(f"\n🏁 [CAMPAIGN #{campaign.id} FULLY COMPLETED]:")
    print(f"   Total Leads: {campaign.total_leads}")
    print(f"   Total Answered Across All 3 Stages: {campaign.answered_count}")
    print(f"   Total Missed After All 3 Retries: {campaign.missed_count}")


@csrf_exempt
@api_view(["POST"])
def sarvam_upload_campaign_api(request, agent_slug=None):
    """
    Uploads an Excel or CSV file containing candidate records and launches a 3-Stage
    multi-retry campaign with live tracking and automated follow-up.
    POST /api/sarvam/<slug>/leads/upload-campaign/ or /api/sarvam/leads/upload-campaign/
    """
    import threading
    import pandas as pd
    from datetime import datetime
    from conversations.models import SarvamAgent, SarvamCampaign, SarvamCampaignLead, SystemMaintenanceConfig

    # Maintenance Check: Block Excel campaign upload & launching during maintenance
    m_config = SystemMaintenanceConfig.get_config()
    if m_config.is_active:
        return Response({
            "error": m_config.message,
            "maintenance_active": True
        }, status=503)

    # Resolve agent
    slug = agent_slug or request.data.get("agent_slug")
    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)

    sarvam_agent = None
    if slug:
        sarvam_agent = allowed_agent_objs.filter(slug=slug).first()
        if not sarvam_agent and not is_superuser:
            return Response({"error": "Access denied for requested agent."}, status=403)
    if not sarvam_agent:
        sarvam_agent = allowed_agent_objs.first()

    if not sarvam_agent and not is_superuser:
        return Response({"error": "No assigned Sarvam agent found for this account."}, status=400)

    if sarvam_agent and getattr(sarvam_agent, "is_minutes_exhausted", False):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "error": f"Campaign cannot be started: Call minutes limit ({sarvam_agent.allocated_minutes}m) is exhausted for '{sarvam_agent.name}'. To continue service, please add minutes.",
            "message": f"Campaign cannot be started: Call minutes limit ({sarvam_agent.allocated_minutes}m) is exhausted for '{sarvam_agent.name}'. To continue service, please add minutes.",
            "remaining_minutes": 0,
        }, status=400)

    # Per-User Active Campaign Lock: a user cannot start a second campaign while one of theirs is still running
    if request.user and request.user.is_authenticated:
        active_user_campaign = SarvamCampaign.objects.filter(
            created_by=request.user,
            status__in=[
                "RUNNING_MAIN",
                "WAITING_RETRY_1",
                "RUNNING_RETRY_1",
                "WAITING_RETRY_2",
                "RUNNING_RETRY_2",
            ],
        ).order_by("-created_at").first()
        if active_user_campaign:
            return Response({
                "status": "error",
                "code": "ACTIVE_CAMPAIGN_EXISTS",
                "active_campaign_id": active_user_campaign.id,
                "active_campaign_name": active_user_campaign.name,
                "active_campaign_status": active_user_campaign.status,
                "error": (
                    f"You already have an active campaign running ('{active_user_campaign.name}' — "
                    f"{active_user_campaign.status}). Please wait for it to finish or cancel it before starting a new campaign."
                ),
                "message": (
                    f"You already have an active campaign running ('{active_user_campaign.name}' — "
                    f"{active_user_campaign.status}). Please wait for it to finish or cancel it before starting a new campaign."
                ),
            }, status=409)

    if "file" not in request.FILES and "excel_file" not in request.FILES:
        return Response({"error": "No file uploaded. Please select an Excel or CSV file."}, status=400)

    file_obj = request.FILES.get("file") or request.FILES.get("excel_file")
    campaign_name = request.data.get("campaign_name") or f"Campaign {datetime.now().strftime('%d %b %Y %H:%M')}"
    raw_delay = request.data.get("delay_sec")
    try:
        delay_sec = int(raw_delay) if raw_delay is not None and str(raw_delay).strip() != "" else 10
    except (ValueError, TypeError):
        delay_sec = 10
    delay_sec = max(2, min(delay_sec, 60))

    file_name = file_obj.name.lower()
    try:
        if file_name.endswith(".csv"):
            df = pd.read_csv(file_obj)
        elif file_name.endswith(".xlsx") or file_name.endswith(".xls"):
            df = pd.read_excel(file_obj)
        else:
            return Response({"error": "Unsupported file format. Please upload a .xlsx, .xls, or .csv file."}, status=400)
    except Exception as e:
        return Response({"error": f"Failed to parse spreadsheet: {str(e)}"}, status=400)

    if df.empty:
        return Response({"error": "Uploaded file contains no rows."}, status=400)

    # Validate maximum 600 leads per campaign limit
    if len(df) > 600:
        return Response({
            "status": "error",
            "code": "LEAD_LIMIT_EXCEEDED",
            "error": f"Upload limit exceeded! Maximum allowed limit is 600 leads per campaign. Your file contains {len(df)} rows. Please reduce your list to 600 or fewer rows and try again."
        }, status=400)

    # Flexible column header mapping (matches only Phone and Name)
    cols = {str(c).strip().lower(): c for c in df.columns}

    phone_col = None
    for p_key in ["phone", "phone number", "phone_number", "contact", "mobile", "number", "mobile_number", "contact_number"]:
        if p_key in cols:
            phone_col = cols[p_key]
            break

    if not phone_col:
        return Response({
            "status": "error",
            "code": "INVALID_EXCEL_FORMAT",
            "error": f"Invalid Excel format! Could not find a valid 'phone_number' or 'user_name' column. Headers found: {', '.join(list(df.columns))}. Please download our sample template for the correct format.",
            "sample_template_url": "/api/sarvam/leads/sample-template/"
        }, status=400)

    name_col = None
    for n_key in [
        "user_name", "user name", "username", "customer_name", "customer name", 
        "customer", "client_name", "client name", "client", "person_name", 
        "person name", "person", "name", "candidate name", "candidate_name", 
        "full name", "full_name", "first_name", "first name", "lead_name", "lead name"
    ]:
        if n_key in cols:
            name_col = cols[n_key]
            break

    if not name_col:
        for key in cols:
            if "name" in key or "user" in key or "customer" in key or "client" in key:
                name_col = cols[key]
                break

    # Find Position Column
    pos_col = None
    for r_key in ["position", "applied position", "applied_position", "role", "job"]:
        if r_key in cols:
            pos_col = cols[r_key]
            break

    # Find Language Column
    lang_col = None
    for l_key in ["language", "lang", "preferred_language"]:
        if l_key in cols:
            lang_col = cols[l_key]
            break
    parsed_records = []
    for idx, row in df.iterrows():
        raw_phone = str(row.get(phone_col, "") or "").strip()
        if not raw_phone or raw_phone.lower() in ["nan", "none", "null"]:
            continue

        if raw_phone.endswith(".0"):
            raw_phone = raw_phone[:-2]
        digits = "".join(filter(str.isdigit, raw_phone))
        if len(digits) < 10:
            continue

        c_name = str(row.get(name_col, "Candidate") if name_col else "Candidate").strip()
        if not c_name or c_name.lower() in ["nan", "none", "null"]:
            c_name = f"Candidate #{idx+1}"

        # Dynamically capture all additional columns (e.g. model, car_model, vehicle, city, area, budget, etc.)
        extra_vars = {}
        for orig_col in df.columns:
            if orig_col not in [phone_col, name_col]:
                val = row.get(orig_col)
                if val is not None and not pd.isna(val):
                    val_str = str(val).strip()
                    if val_str and val_str.lower() not in ["nan", "none", "null"]:
                        norm_key = str(orig_col).strip().lower().replace(" ", "_")
                        extra_vars[norm_key] = val_str
                        extra_vars[str(orig_col).strip()] = val_str

        # If a model or product column is detected, use it as applied_position / product interest
        model_name = (
            extra_vars.get("car_model")
            or extra_vars.get("model")
            or extra_vars.get("vehicle")
            or extra_vars.get("product")
            or extra_vars.get("product_interest")
            or extra_vars.get("product_name")
        )

        if model_name:
            c_pos = model_name
        else:
            pos_candidate = (
                extra_vars.get("applied_position")
                or extra_vars.get("position")
                or extra_vars.get("role")
                or extra_vars.get("job")
                or extra_vars.get("designation")
            )
            if pos_candidate:
                c_pos = pos_candidate
            else:
                c_pos = "Samsung Product Inquiry" if (sarvam_agent and "vtech" in sarvam_agent.slug) else "Admission Counselor"

        c_lang = str(row.get(lang_col, "hi-IN") if lang_col else "hi-IN").strip()
        if not c_lang or c_lang.lower() in ["nan", "none", "null"]:
            c_lang = "hi-IN"

        # Capture all extra columns (car_model, car_name, model, city, product, etc.)
        extra_vars = {}
        for col_name in df.columns:
            clean_k = str(col_name).strip().lower().replace(" ", "_")
            if clean_k not in ["phone", "phone_number", "phone number", "contact", "mobile", "number"]:
                val_str = str(row[col_name]).strip()
                if val_str and val_str.lower() not in ["nan", "none", "null"]:
                    extra_vars[clean_k] = val_str

        # Automotive alias helpers: map car_name or model to car_model automatically
        if "car_name" in extra_vars and "car_model" not in extra_vars:
            extra_vars["car_model"] = extra_vars["car_name"]
        elif "model" in extra_vars and "car_model" not in extra_vars:
            extra_vars["car_model"] = extra_vars["model"]
        elif "car" in extra_vars and "car_model" not in extra_vars:
            extra_vars["car_model"] = extra_vars["car"]

        parsed_records.append({
            "phone": digits,
            "name": c_name,
            "position": c_pos,
            "language": c_lang,
            "extra_vars": extra_vars,
            "extra_data": extra_vars,
        })

    if not parsed_records:
        return Response({"error": "No valid phone numbers found in the uploaded file."}, status=400)

    # Create SarvamCampaign in DB
    user = request.user if request.user.is_authenticated else None
    campaign = SarvamCampaign.objects.create(
        name=campaign_name,
        sarvam_agent=sarvam_agent,
        created_by=user,
        excel_file_name=file_obj.name,
        total_leads=len(parsed_records),
        delay_seconds=delay_sec,
        status="RUNNING_MAIN",
        current_stage=1,
    )

    # Bulk create leads with dynamic extra_data
    lead_objs = [
        SarvamCampaignLead(
            campaign=campaign,
            candidate_name=item["name"],
            phone_number=item["phone"],
            applied_position=item["position"],
            language=item.get("language", "hi-IN"),
            extra_variables=item.get("extra_vars", {}),
            extra_data=item.get("extra_data", {}),
            stage_1_status="PENDING",
            final_status="IN_PROGRESS",
        )
        for item in parsed_records
    ]
    SarvamCampaignLead.objects.bulk_create(lead_objs)

    # Spawn background thread to run 3 stages
    t = threading.Thread(target=_run_multi_stage_campaign, args=(campaign.id,), daemon=True)
    t.start()

    return Response({
        "status": "success",
        "message": f"3-Stage Campaign '{campaign_name}' launched with {len(parsed_records)} leads.",
        "campaign_id": campaign.id,
        "campaign_name": campaign.name,
        "total_leads": campaign.total_leads,
        "delay_sec": delay_sec,
        "agent": sarvam_agent.name if sarvam_agent else "default",
    }, status=200)


def _is_subuser_restricted(user):
    """
    Returns True if user is a sub-user (created by an owner account)
    and does NOT have team management permission.
    """
    if not user or not user.is_authenticated:
        return False
    if getattr(user, 'is_superuser', False):
        return False
    user_prof = getattr(user, 'profile', None)
    if not user_prof:
        return False
    user_p = getattr(user_prof, 'custom_permissions', {}) or {}
    return bool(user_prof.created_by and not user_p.get("can_manage_team"))


@api_view(["GET"])
def sarvam_campaigns_list_api(request, agent_slug=None):
    """
    Returns list of all Sarvam campaigns with their stage breakdown, progress, and metrics.
    GET /api/sarvam/campaigns/list/ or /api/sarvam/<slug>/campaigns/list/
    """
    from conversations.models import SarvamCampaign, SarvamAgent

    slug = agent_slug or request.GET.get("agent")
    is_superuser, allowed_agent_objs = _get_user_allowed_sarvam_agents(request.user)

    sarvam_agent = None
    if slug:
        sarvam_agent = allowed_agent_objs.filter(slug=slug).first()
        if not sarvam_agent and not is_superuser:
            return Response({"error": "Access denied for requested agent."}, status=403)

    if sarvam_agent:
        qs = SarvamCampaign.objects.filter(sarvam_agent=sarvam_agent).order_by("-created_at")
    elif is_superuser:
        qs = SarvamCampaign.objects.all().order_by("-created_at")
    else:
        qs = SarvamCampaign.objects.filter(sarvam_agent__in=allowed_agent_objs).order_by("-created_at")

    if _is_subuser_restricted(request.user):
        qs = qs.filter(created_by=request.user)

    campaigns_data = []
    for c in qs:
        # Compute live progress percent
        prog = 0
        if c.total_leads > 0:
            if c.status == "COMPLETED":
                prog = 100
            elif c.status == "WAITING_RETRY_1":
                prog = 33.3
            elif c.status == "WAITING_RETRY_2":
                prog = 66.6
            elif c.current_stage == 1:
                prog = round((c.stage_1_dispatched / c.total_leads) * 33, 1)
            elif c.current_stage == 2:
                s1_p = 33
                s2_p = (c.stage_2_dispatched / max(1, c.stage_1_missed)) * 33 if c.stage_1_missed > 0 else 33
                prog = round(s1_p + s2_p, 1)
            elif c.current_stage == 3:
                s1_p = 33
                s2_p = 33
                s3_p = (c.stage_3_dispatched / max(1, c.stage_2_missed)) * 34 if c.stage_2_missed > 0 else 34
                prog = round(s1_p + s2_p + s3_p, 1)

        campaigns_data.append({
            "id": c.id,
            "name": c.name,
            "agent_name": c.sarvam_agent.name if c.sarvam_agent else "Default Agent",
            "agent_slug": c.sarvam_agent.slug if c.sarvam_agent else "",
            "excel_file_name": c.excel_file_name,
            "total_leads": c.total_leads,
            "current_stage": c.current_stage,
            "status": c.status,
            "progress_pct": min(100, max(0, prog)),
            "answered_count": c.answered_count,
            "missed_count": c.missed_count,
            "stage_1": {
                "dispatched": c.stage_1_dispatched,
                "answered": c.stage_1_answered,
                "missed": c.stage_1_missed,
            },
            "stage_2": {
                "dispatched": c.stage_2_dispatched,
                "answered": c.stage_2_answered,
                "missed": c.stage_2_missed,
            },
            "stage_3": {
                "dispatched": c.stage_3_dispatched,
                "answered": c.stage_3_answered,
                "missed": c.stage_3_missed,
            },
            "created_at": timezone.localtime(c.created_at).strftime("%d %b %Y, %I:%M %p") if c.created_at else "N/A",
            "created_at_display": timezone.localtime(c.created_at).strftime("%d %b %Y, %I:%M %p") if c.created_at else "N/A",
            "created_by_user": (
                f"{c.created_by.username} (Sub-user)" if (c.created_by and hasattr(c.created_by, 'profile') and c.created_by.profile.created_by)
                else (c.created_by.username if c.created_by else "Main Admin")
            ),
        })

    return Response({
        "status": "success",
        "total": len(campaigns_data),
        "campaigns": campaigns_data
    }, status=200)


def _extract_lead_status_and_reasons(lead):
    """
    Extracts the precise STATUS (with reason tags) and AI Call Summary for a campaign lead.
    Returns: (status_text, call_summary_text, status_category)
    """
    best_call = None
    if lead.stage_3_call and (lead.stage_3_status == "ANSWERED" or lead.stage_3_call.duration_seconds > 0 or lead.stage_3_call.transcript):
        best_call = lead.stage_3_call
    elif lead.stage_2_call and (lead.stage_2_status == "ANSWERED" or lead.stage_2_call.duration_seconds > 0 or lead.stage_2_call.transcript):
        best_call = lead.stage_2_call
    elif lead.stage_1_call and (lead.stage_1_status == "ANSWERED" or lead.stage_1_call.duration_seconds > 0 or lead.stage_1_call.transcript):
        best_call = lead.stage_1_call
    elif lead.last_call_record:
        best_call = lead.last_call_record
    elif lead.stage_1_call:
        best_call = lead.stage_1_call

    if lead.final_status == "MISSED_ALL_RETRIES" or (not best_call and lead.final_status == "MISSED"):
        return ("NO ANSWER / MISSED", "Customer did not answer across all 3 retry attempts.", "NO_ANSWER")

    if not best_call and lead.final_status in ["PENDING", "IN_PROGRESS"]:
        return ("IN PROGRESS", "Calling campaign currently in progress...", "IN_PROGRESS")

    if not best_call:
        return ("NO ANSWER / MISSED", "No call record found for this lead.", "NO_ANSWER")

    summary_dict = best_call.summary if isinstance(best_call.summary, dict) else {}
    tags = summary_dict.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    elif not isinstance(tags, list):
        tags = []

    call_summary = summary_dict.get("call_summary") or ""
    raw_status = str(summary_dict.get("final_status") or best_call.status or lead.final_status or "").upper().strip()

    # If call was answered or has content, but tags or summary are missing, run quick analysis
    if (not tags or not call_summary) and (best_call.transcript or best_call.duration_seconds > 0):
        try:
            from conversations.services.call_summarizer import analyze_call_transcript
            analysis = analyze_call_transcript(
                transcript=best_call.transcript or "",
                candidate_name=lead.candidate_name,
                duration_seconds=best_call.duration_seconds,
                agent_name=best_call.sarvam_agent.name if best_call.sarvam_agent else "Agent",
                extra_vars=summary_dict
            )
            tags = analysis.get("tags") or []
            call_summary = analysis.get("call_summary") or ""
            raw_status = analysis.get("final_status") or raw_status
            summary_dict.update({
                "tags": tags,
                "call_summary": call_summary,
                "final_status": raw_status,
                "sentiment": analysis.get("sentiment", "NEUTRAL")
            })
            best_call.summary = summary_dict
            best_call.status = raw_status
            best_call.save(update_fields=["summary", "status", "updated_at", "billed_seconds"])
        except Exception:
            pass

    classified = classify_sarvam_lead_status(raw_status, summary_dict, best_call.transcript, best_call.duration_seconds)

    if classified == "INTERVIEW" or raw_status in ["INTERESTED", "HIGH_INTENT", "INTERVIEW", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
        reason_tags = [t for t in tags if t.lower() not in ["interested", "interview", "positive", "high intent", "answered"]]
        if reason_tags:
            status_text = f"INTERESTED - {', '.join(reason_tags)}"
        else:
            status_text = "INTERESTED - High Intent"
        category = "INTERESTED"

    elif classified == "NOT_INTERESTED" or raw_status in ["NOT_INTERESTED", "DECLINED", "REJECTED"]:
        reason_tags = [t for t in tags if t.lower() not in ["not interested", "declined", "rejected", "answered"]]
        if reason_tags:
            status_text = f"NOT INTERESTED - {', '.join(reason_tags)}"
        else:
            status_text = "NOT INTERESTED - Declined Offer"
        category = "NOT_INTERESTED"

    elif classified == "CALLBACK" or raw_status in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"]:
        reason_tags = [t for t in tags if t.lower() not in ["callback", "callback requested", "follow up", "answered"]]
        if reason_tags:
            status_text = f"CALLBACK - {', '.join(reason_tags)}"
        else:
            status_text = "CALLBACK - Callback Requested"
        category = "CALLBACK"

    elif classified == "MISMATCH" or raw_status in ["MISMATCH", "ROLE_MISMATCH"]:
        reason_tags = [t for t in tags if t.lower() not in ["mismatch", "role mismatch", "requirements mismatch", "answered"]]
        if reason_tags:
            status_text = f"MISMATCH - {', '.join(reason_tags)}"
        else:
            status_text = "MISMATCH - Requirements Mismatch"
        category = "MISMATCH"

    elif classified == "NO_ANSWER" or raw_status in ["NO_ANSWER", "MISSED", "BUSY", "FAILED", "CANCELLED", "TIMEOUT"]:
        status_text = "NO ANSWER / MISSED"
        category = "NO_ANSWER"

    else:
        if best_call.duration_seconds < 5 and not best_call.transcript:
            status_text = "NO ANSWER / MISSED"
            category = "NO_ANSWER"
        else:
            if tags:
                status_text = f"COMPLETED - {', '.join(tags)}"
            else:
                status_text = "COMPLETED - General Inquiry"
            category = "COMPLETED"

    if not call_summary:
        if category == "NO_ANSWER":
            call_summary = "Call was missed or not answered."
        elif category == "INTERESTED":
            call_summary = "Customer expressed interest during the call."
        elif category == "NOT_INTERESTED":
            call_summary = "Customer declined or indicated no interest."
        elif category == "CALLBACK":
            call_summary = "Customer requested callback or details via WhatsApp."
        else:
            call_summary = "Call completed."

    return (status_text, call_summary, category)


@api_view(["GET"])
def sarvam_campaign_detail_api(request, campaign_id):
    """
    Returns full details of a single campaign including all leads with 3-stage attempt breakdown.
    GET /api/sarvam/campaigns/<id>/detail/
    """
    from conversations.models import SarvamCampaign

    campaign = SarvamCampaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({"error": "Campaign not found"}, status=404)

    if _is_subuser_restricted(request.user) and campaign.created_by != request.user:
        return Response({"error": "Access denied. You can only view details of campaigns created by your account."}, status=403)

    leads_data = []
    for lead in campaign.leads.all().order_by("id"):
        s1_dur = round(lead.stage_1_call.duration_seconds, 1) if lead.stage_1_call else 0.0
        s2_dur = round(lead.stage_2_call.duration_seconds, 1) if lead.stage_2_call else 0.0
        s3_dur = round(lead.stage_3_call.duration_seconds, 1) if lead.stage_3_call else 0.0

        status_text, call_summary, category = _extract_lead_status_and_reasons(lead)

        leads_data.append({
            "id": lead.id,
            "candidate_name": lead.candidate_name,
            "phone_number": lead.phone_number,
            "stage_1_status": lead.stage_1_status,
            "stage_1_duration": s1_dur,
            "stage_2_status": lead.stage_2_status,
            "stage_2_duration": s2_dur,
            "stage_3_status": lead.stage_3_status,
            "stage_3_duration": s3_dur,
            "final_status": lead.final_status,
            "status_text": status_text,
            "status_category": category,
            "call_summary": call_summary,
            "total_attempts": lead.total_attempts,
            "last_call_time": timezone.localtime(lead.last_call_record.created_at).strftime("%d %b %Y, %I:%M %p") if (lead.last_call_record and lead.last_call_record.created_at) else "N/A",
        })

    camp_dt = timezone.localtime(campaign.created_at) if campaign.created_at else None
    return Response({
        "status": "success",
        "campaign": {
            "id": campaign.id,
            "name": campaign.name,
            "agent_name": campaign.sarvam_agent.name if campaign.sarvam_agent else "Default",
            "total_leads": campaign.total_leads,
            "current_stage": campaign.current_stage,
            "status": campaign.status,
            "answered_count": campaign.answered_count,
            "missed_count": campaign.missed_count,
            "created_at": camp_dt.strftime("%d %b %Y, %I:%M %p") if camp_dt else "N/A",
            "created_at_display": camp_dt.strftime("%d %b %Y, %I:%M %p") if camp_dt else "N/A",
        },
        "total_leads": len(leads_data),
        "leads": leads_data
    }, status=200)


@api_view(["POST"])
def sarvam_campaign_cancel_api(request, campaign_id):
    """Cancels an active running campaign."""
    from conversations.models import SarvamCampaign
    campaign = SarvamCampaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({"error": "Campaign not found"}, status=404)

    if _is_subuser_restricted(request.user) and campaign.created_by != request.user:
        return Response({"error": "Access denied. You can only cancel campaigns created by your account."}, status=403)

    campaign.status = "CANCELLED"
    campaign.save(update_fields=["status"])
    return Response({"status": "success", "message": f"Campaign #{campaign_id} cancelled."}, status=200)


@api_view(["GET"])
def sarvam_admin_all_campaigns_api(request):
    """
    Superadmin API: Returns all live & past campaigns across all clients, sub-users, and voice agents.
    GET /api/sarvam/admin/campaigns/
    """
    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required"}, status=401)
    
    if not request.user.is_superuser:
        return Response({"error": "Access denied. Superadmin access required."}, status=403)

    from conversations.models import SarvamCampaign
    campaigns = SarvamCampaign.objects.filter(created_by__isnull=False).select_related(
        "sarvam_agent", "created_by", "created_by__profile", "created_by__profile__created_by"
    ).order_by("-created_at")

    result = []
    for c in campaigns:
        creator = c.created_by
        creator_name = creator.username if creator else "System / Unspecified"
        
        creator_prof = getattr(creator, "profile", None) if creator else None
        owner_name = None
        if creator_prof and creator_prof.created_by:
            owner_name = creator_prof.created_by.username
            is_subuser = True
        else:
            is_subuser = False

        agent = c.sarvam_agent
        agent_name = agent.name if agent else "Default Agent"
        agent_slug = agent.slug if agent else ""

        result.append({
            "id": c.id,
            "name": c.name,
            "excel_file_name": c.excel_file_name or "N/A",
            "creator_username": creator_name,
            "is_subuser": is_subuser,
            "owner_username": owner_name,
            "agent_name": agent_name,
            "agent_slug": agent_slug,
            "status": c.status,
            "current_stage": c.current_stage,
            "total_leads": c.total_leads,
            "stage_1_answered": c.stage_1_answered,
            "stage_1_missed": c.stage_1_missed,
            "stage_2_answered": c.stage_2_answered,
            "stage_2_missed": c.stage_2_missed,
            "stage_3_answered": c.stage_3_answered,
            "stage_3_missed": c.stage_3_missed,
            "answered_count": c.answered_count,
            "created_at": timezone.localtime(c.created_at).isoformat() if c.created_at else "",
            "created_at_display": timezone.localtime(c.created_at).strftime("%d %b %Y, %I:%M %p") if c.created_at else "N/A",
        })

    return Response({
        "status": "success",
        "total_campaigns": len(result),
        "active_running": sum(1 for x in result if x["status"] in ["RUNNING", "QUEUED", "IN_PROGRESS"]),
        "campaigns": result
    }, status=200)


@api_view(["POST"])
def sarvam_admin_campaign_action_api(request, campaign_id):
    """
    Superadmin API: Controls status (PAUSE, RESUME, CANCEL) of any campaign across any voice agent.
    POST /api/sarvam/admin/campaigns/<id>/action/
    body: {"action": "PAUSE" | "RESUME" | "CANCEL"}
    """
    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required"}, status=401)
    if not request.user.is_superuser:
        return Response({"error": "Access denied. Superadmin access required."}, status=403)

    action = str(request.data.get("action", "")).upper().strip()
    from conversations.models import SarvamCampaign
    campaign = SarvamCampaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({"error": "Campaign not found"}, status=404)

    if action == "PAUSE":
        campaign.status = "PAUSED"
    elif action == "RESUME":
        campaign.status = "RUNNING"
    elif action == "CANCEL":
        campaign.status = "CANCELLED"
    else:
        return Response({"error": "Invalid action. Use PAUSE, RESUME, or CANCEL."}, status=400)

    campaign.save(update_fields=["status"])
    return Response({"status": "success", "message": f"Campaign #{campaign_id} status updated to {campaign.status}."}, status=200)


# ======================================================
# POSTMAN SYSTEM MAINTENANCE & ZERO-DOWNTIME DEPLOYMENT APIs
# ======================================================

@api_view(["POST"])
@permission_classes([AllowAny])
def system_maintenance_enable_api(request):
    """
    POSTMAN MAINTENANCE API: Enables Maintenance Mode for production code deployments.
    Headers or Body: secret_key or X-Admin-Secret-Key
    Disables trigger call & campaign upload buttons for all clients, while leaving platform exploration active.
    POST /api/system/maintenance/enable/
    """
    sec = request.headers.get("X-Admin-Secret-Key") or request.data.get("secret_key")
    from conversations.models import SystemMaintenanceConfig, SarvamCampaign
    config = SystemMaintenanceConfig.get_config()

    if not sec or sec.strip() != config.secret_key.strip():
        return Response({"error": "Invalid or missing admin secret key."}, status=403)

    msg = request.data.get("message") or "System is under maintenance for 10 minutes. Please try again after 10 minutes."
    config.is_active = True
    config.message = msg
    config.save()

    # Safely pause running campaigns to avoid dropped calls during deployment
    running_campaigns = SarvamCampaign.objects.filter(status__icontains="RUNNING")
    paused_count = running_campaigns.count()
    running_campaigns.update(status="PAUSED")

    return Response({
        "status": "success",
        "maintenance_active": True,
        "message": f"Maintenance Mode ENABLED. Call trigger & campaign buttons are now disabled for all clients. {paused_count} running campaign(s) safely paused.",
        "maintenance_notice": config.message,
        "active_campaigns_paused": paused_count
    }, status=200)


@api_view(["POST"])
@permission_classes([AllowAny])
def system_maintenance_disable_api(request):
    """
    POSTMAN MAINTENANCE API: Disables Maintenance Mode after code deployment finishes.
    Headers or Body: secret_key or X-Admin-Secret-Key
    Re-enables call triggering & campaign uploading for all clients.
    POST /api/system/maintenance/disable/
    """
    sec = request.headers.get("X-Admin-Secret-Key") or request.data.get("secret_key")
    from conversations.models import SystemMaintenanceConfig
    config = SystemMaintenanceConfig.get_config()

    if not sec or sec.strip() != config.secret_key.strip():
        return Response({"error": "Invalid or missing admin secret key."}, status=403)

    config.is_active = False
    config.save()

    return Response({
        "status": "success",
        "maintenance_active": False,
        "message": "Maintenance Mode DISABLED. All client buttons & call features are now fully enabled and operational!"
    }, status=200)


@api_view(["GET"])
@permission_classes([AllowAny])
def system_maintenance_status_api(request):
    """
    Public Status API: Used by Postman and dashboard polling.
    Returns whether maintenance mode is active and the maintenance notice message.
    GET /api/system/maintenance/status/
    """
    from conversations.models import SystemMaintenanceConfig
    config = SystemMaintenanceConfig.get_config()
    return Response({
        "maintenance_active": config.is_active,
        "message": config.message if config.is_active else ""
    }, status=200)



def _extract_preferred_store(lead):
    """Extracts preferred store or location from call summary and dynamic variables."""
    best_call = lead.stage_3_call or lead.stage_2_call or lead.stage_1_call or lead.last_call_record
    if best_call and isinstance(best_call.summary, dict):
        s = best_call.summary
        for k in ["preferred_store", "recommended_store", "store_name", "store_location", "store", "customer_area", "area", "location", "city"]:
            val = s.get(k)
            if val and str(val).strip() and str(val).strip().lower() not in ["none", "null", "unknown", "n/a", ""]:
                return str(val).strip()

    for data_dict in [getattr(lead, "extra_variables", {}), getattr(lead, "extra_data", {})]:
        if isinstance(data_dict, dict):
            for k in ["preferred_store", "recommended_store", "store_name", "store_location", "store", "area", "city", "location"]:
                val = data_dict.get(k)
                if val and str(val).strip() and str(val).strip().lower() not in ["none", "null", "unknown", "n/a", ""]:
                    return str(val).strip()

    return "N/A"


@api_view(["GET"])
def sarvam_campaign_export_full_api(request, campaign_id):
    """
    Generates and downloads a comprehensive Excel file of the whole campaign,
    including candidate lead details, preferred store/location, 3-stage status, STATUS tags, and AI call summary.
    GET /api/sarvam/campaigns/<id>/export-full/
    """
    from conversations.models import SarvamCampaign
    from django.http import HttpResponse
    import io
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    campaign = SarvamCampaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({"error": "Campaign not found"}, status=404)

    if _is_subuser_restricted(request.user) and campaign.created_by != request.user:
        return Response({"error": "Access denied. You can only export campaigns created by your account."}, status=403)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Full Campaign Report"

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_left_wrap = Alignment(horizontal="left", vertical="center", wrap_text=True)

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    headers = [
        "S.No",
        "Candidate Name",
        "Phone Number",
        "STATUS",
        "Interest Status",
        "Preferred Store",
        "Stage 1 (Main)",
        "Stage 2 (Retry 1)",
        "Stage 3 (Retry 2 - Final)",
        "Final Outcome",
        "AI Call Summary",
        "Total Attempts",
        "Last Call Time",
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center
        cell.border = thin_border

    ws.row_dimensions[1].height = 28

    leads = campaign.leads.all().order_by("id")
    for idx, lead in enumerate(leads, start=1):
        last_time = ""
        if lead.last_call_record and lead.last_call_record.created_at:
            last_time = timezone.localtime(lead.last_call_record.created_at).strftime("%d %b %Y, %I:%M %p")
        elif lead.created_at:
            last_time = timezone.localtime(lead.created_at).strftime("%d %b %Y, %I:%M %p")

        status_text, call_summary, category = _extract_lead_status_and_reasons(lead)
        pref_store = _extract_preferred_store(lead)

        # Exact status mapping for Interest Status column
        if category == "INTERESTED":
            interest_mapped = "Interested"
        elif category == "CALLBACK":
            interest_mapped = "Callback"
        elif category == "COMPLETED":
            interest_mapped = "Completed"
        elif category == "NOT_INTERESTED":
            interest_mapped = "Not Interested"
        elif category == "MISMATCH":
            interest_mapped = "Mismatch"
        else:
            interest_mapped = "No Answer / Missed"

        row = [
            idx,
            lead.candidate_name,
            lead.phone_number,
            status_text,
            interest_mapped,
            pref_store,
            lead.stage_1_status,
            lead.stage_2_status,
            lead.stage_3_status,
            lead.final_status,
            call_summary,
            lead.total_attempts,
            last_time,
        ]
        ws.append(row)
        curr_row = idx + 1
        ws.row_dimensions[curr_row].height = 26
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=curr_row, column=col_num)
            cell.border = thin_border
            if col_num in [2, 3, 4, 6]:
                cell.alignment = align_left
            elif col_num == 11:
                cell.alignment = align_left_wrap
            else:
                cell.alignment = align_center

            # Highlight STATUS column with tags & reason (col 4)
            if col_num == 4:
                if category == "INTERESTED":
                    cell.fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
                    cell.font = Font(color="166534", bold=True)
                elif category == "NOT_INTERESTED":
                    cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                    cell.font = Font(color="991B1B", bold=True)
                elif category == "CALLBACK":
                    cell.fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
                    cell.font = Font(color="92400E", bold=True)
                elif category == "MISMATCH":
                    cell.fill = PatternFill(start_color="F3E8FF", end_color="F3E8FF", fill_type="solid")
                    cell.font = Font(color="6B21A8", bold=True)
                elif category == "NO_ANSWER":
                    cell.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
                    cell.font = Font(color="475569", bold=True)
                elif category == "COMPLETED":
                    cell.fill = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
                    cell.font = Font(color="1E40AF", bold=True)

            # Highlight Interest Status column (col 5)
            elif col_num == 5:
                if interest_mapped == "Interested":
                    cell.fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
                    cell.font = Font(color="166534", bold=True)
                elif interest_mapped == "Callback":
                    cell.fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
                    cell.font = Font(color="92400E", bold=True)
                elif interest_mapped == "Completed":
                    cell.fill = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
                    cell.font = Font(color="1E40AF", bold=True)
                elif interest_mapped == "Not Interested":
                    cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                    cell.font = Font(color="991B1B", bold=True)
                elif interest_mapped == "Mismatch":
                    cell.fill = PatternFill(start_color="F3E8FF", end_color="F3E8FF", fill_type="solid")
                    cell.font = Font(color="6B21A8", bold=True)
                else:
                    cell.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
                    cell.font = Font(color="475569", bold=True)

            # Highlight Final Outcome column (col 10)
            elif col_num == 10:
                if lead.final_status == "ANSWERED":
                    cell.fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
                    cell.font = Font(color="166534", bold=True)
                elif lead.final_status == "MISSED_ALL_RETRIES":
                    cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                    cell.font = Font(color="991B1B", bold=True)

    for col in ws.columns:
        col_idx = col[0].column
        col_letter = get_column_letter(col_idx)
        if col_idx == 4:
            ws.column_dimensions[col_letter].width = 38
        elif col_idx == 5:
            ws.column_dimensions[col_letter].width = 20
        elif col_idx == 6:
            ws.column_dimensions[col_letter].width = 25
        elif col_idx == 11:
            ws.column_dimensions[col_letter].width = 50
        else:
            max_len = max(len(str(cell.value or '')) for cell in col)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    clean_cname = "".join(c for c in campaign.name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"Campaign_{campaign.id}_{clean_cname}_Full_Report.xlsx"

    response = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@api_view(["GET"])
def sarvam_campaign_export_missed_api(request, campaign_id):
    """
    Generates and downloads an Excel file containing ONLY the candidate numbers
    that missed all 3 retry attempts (Stage 1, Stage 2, Stage 3).
    GET /api/sarvam/campaigns/<id>/export-missed/
    """
    from conversations.models import SarvamCampaign
    from django.http import HttpResponse
    import io
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    campaign = SarvamCampaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({"error": "Campaign not found"}, status=404)

    if _is_subuser_restricted(request.user) and campaign.created_by != request.user:
        return Response({"error": "Access denied. You can only export campaigns created by your account."}, status=403)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Missed Numbers (3 Retries)"

    header_fill = PatternFill(start_color="991B1B", end_color="991B1B", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    headers = [
        "S.No",
        "Candidate Name",
        "Phone Number",
        "Total Retries Made",
        "Final Outcome",
        "Stage 1 Attempt Time",
        "Stage 2 (Retry 1) Time",
        "Stage 3 (Retry 2) Time",
        "Follow-up Recommendation",
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center
        cell.border = thin_border

    ws.row_dimensions[1].height = 28

    missed_leads = campaign.leads.filter(final_status="MISSED_ALL_RETRIES").order_by("id")
    for idx, lead in enumerate(missed_leads, start=1):
        t1 = timezone.localtime(lead.stage_1_call.created_at).strftime("%d %b %Y, %I:%M %p") if (lead.stage_1_call and lead.stage_1_call.created_at) else "N/A"
        t2 = timezone.localtime(lead.stage_2_call.created_at).strftime("%d %b %Y, %I:%M %p") if (lead.stage_2_call and lead.stage_2_call.created_at) else "N/A"
        t3 = timezone.localtime(lead.stage_3_call.created_at).strftime("%d %b %Y, %I:%M %p") if (lead.stage_3_call and lead.stage_3_call.created_at) else "N/A"

        row = [
            idx,
            lead.candidate_name,
            lead.phone_number,
            f"{lead.total_attempts} Attempts",
            "Missed All 3 Retries (No Answer)",
            t1,
            t2,
            t3,
            "WhatsApp message or Manual Sales Call Recommended",
        ]
        ws.append(row)
        curr_row = idx + 1
        ws.row_dimensions[curr_row].height = 22
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=curr_row, column=col_num)
            cell.border = thin_border
            cell.alignment = align_left if col_num in [2, 3, 9] else align_center
            if col_num == 5:
                cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                cell.font = Font(color="991B1B", bold=True)

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 14)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    clean_cname = "".join(c for c in campaign.name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"Campaign_{campaign.id}_{clean_cname}_Final_Missed_Numbers.xlsx"

    response = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@api_view(["GET"])
def sarvam_sample_template_api(request):
    """Generates and downloads a clean sample Excel template for Sarvam AI Campaign upload."""
    import pandas as pd
    from django.http import HttpResponse
    import io

    sample_data = [
        {
            "user_name": "Rajesh Sharma",
            "phone_number": "91525XXXXX",
            "car_model": "Creta SX",
            "car_number": "GJ01AB1234"
        },
        {
            "user_name": "Priya Patel",
            "phone_number": "99525XXXXX",
            "car_model": "Scorpio-N",
            "car_number": "GJ18CD5678"
        },
        {
            "user_name": "Amit Kumar",
            "phone_number": "91525XXXXX",
            "car_model": "Thar 4x4",
            "car_number": "MH02EF9012"
        },
        {
            "user_name": "NOTE: car_model and car_number columns are optional — delete them if not needed.",
            "phone_number": "",
            "car_model": "",
            "car_number": ""
        }
    ]



    df_data = pd.DataFrame(sample_data)

    notes_data = [
        {"Column Name": "user_name", "Status": "Required", "Note / Instruction": "Customer's full name"},
        {"Column Name": "phone_number", "Status": "Required", "Note / Instruction": "10-digit mobile number"},
        {"Column Name": "car_model", "Status": "Optional", "Note / Instruction": "Automobile vehicle model — Delete this column if not needed for your business"},
        {"Column Name": "car_number", "Status": "Optional", "Note / Instruction": "Vehicle registration number — Delete this column if not needed for your business"}
    ]
    df_notes = pd.DataFrame(notes_data)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df_data.to_excel(writer, index=False, sheet_name="Campaign_Data")
        df_notes.to_excel(writer, index=False, sheet_name="Instructions_&_Notes")
    output.seek(0)


    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="Naavya_AI_campaign_Sarvam_Template.xlsx"'
    return response


@api_view(["GET"])
def sarvam_agent_minutes_status_api(request, agent_slug=None):
    """
    Returns current call minutes balance, used minutes, and quota for an agent.
    GET /api/sarvam/<slug>/minutes/ or /api/sarvam/agents/<slug>/minutes/
    """
    from conversations.models import SarvamAgent
    slug = agent_slug or request.GET.get("agent_slug") or request.GET.get("agent")
    agent = None
    if slug:
        agent = SarvamAgent.objects.filter(slug=slug).first()
    if not agent:
        agent = SarvamAgent.objects.filter(is_active=True).first()

    if not agent:
        return Response({"error": "No active agent found."}, status=404)

    return Response({
        "status": "success",
        "agent_name": agent.name,
        "agent_slug": agent.slug,
        "allocated_minutes": agent.allocated_minutes,
        "used_minutes": agent.total_used_minutes,
        "used_seconds": agent.total_used_seconds,
        "remaining_minutes": agent.remaining_minutes,
        "remaining_seconds": agent.remaining_seconds,
        "is_exhausted": agent.is_minutes_exhausted,
        "usage_percentage": agent.usage_percentage,
    }, status=200)


@api_view(["POST", "PATCH"])
@permission_classes([IsAuthenticated])
def sarvam_adjust_agent_minutes_api(request, agent_slug=None):
    """
    Admin endpoint to add, subtract, or set call minutes limit and override used minutes for a SarvamAgent.
    POST /api/sarvam/<slug>/adjust-minutes/ or /api/sarvam/agents/<slug>/adjust-minutes/
    Body: {"action": "ADD"|"SUBTRACT"|"SET", "minutes": 500.0, "used_minutes": 10.5, "note": "Recharge"}
    """
    is_admin = False
    if request.user.is_superuser:
        is_admin = True
    elif hasattr(request.user, 'profile') and request.user.profile and request.user.profile.role:
        perms = request.user.profile.role.permissions
        if perms.get('is_admin', False):
            is_admin = True
    if hasattr(request.user, 'profile') and request.user.profile and request.user.profile.custom_permissions:
        if request.user.profile.custom_permissions.get('is_admin', False):
            is_admin = True

    if not is_admin:
        return Response({"error": "Unauthorized. Only administrators can adjust minutes quota."}, status=403)

    from conversations.models import SarvamAgent, SarvamAgentMinuteAdjustment
    slug = agent_slug or (request.data or {}).get("agent_slug") or (request.data or {}).get("slug")
    agent_id = (request.data or {}).get("agent_id") or (request.data or {}).get("id")
    agent = None
    if slug:
        agent = SarvamAgent.objects.filter(slug=slug).first()
    if not agent and agent_id:
        try:
            agent = SarvamAgent.objects.filter(id=int(agent_id)).first()
        except (ValueError, TypeError):
            pass

    if not agent:
        return Response({"error": f"Agent '{slug or agent_id}' not found."}, status=404)

    action = str((request.data or {}).get("action", "ADD")).upper()
    old_allocated = agent.allocated_minutes
    amount_str = (request.data or {}).get("minutes")

    created_adjustment = None
    if amount_str is not None:
        try:
            amount = float(amount_str)
        except (ValueError, TypeError):
            return Response({"error": "Invalid minutes amount."}, status=400)

        if amount < 0:
            return Response({"error": "Minutes amount cannot be negative."}, status=400)

        if action == "ADD":
            agent.allocated_minutes += amount
        elif action == "SUBTRACT":
            agent.allocated_minutes = max(0.0, agent.allocated_minutes - amount)
        elif action == "SET":
            agent.allocated_minutes = max(0.0, amount)
        else:
            return Response({"error": "Invalid action. Choose ADD, SUBTRACT, or SET."}, status=400)

        agent.save(update_fields=["allocated_minutes"])

        # Always log ADD/SUBTRACT or any actual SET change in allocated_minutes
        if action in ("ADD", "SUBTRACT") or agent.allocated_minutes != old_allocated:
            note = str((request.data or {}).get("note") or f"Admin panel {action} {amount:g} mins").strip()
            created_adjustment = SarvamAgentMinuteAdjustment.objects.create(
                agent=agent,
                action=action,
                minutes_amount=amount,
                previous_allocated_minutes=old_allocated,
                new_allocated_minutes=agent.allocated_minutes,
                adjusted_by=request.user,
                note=note
            )

    # Optional used_minutes override
    used_mins_override = (request.data or {}).get("used_minutes")
    if used_mins_override is not None:
        try:
            from django.db.models import Sum
            target_used_secs = float(used_mins_override) * 60.0
            billed_sum = float(agent.call_records.aggregate(total=Sum('billed_seconds'))['total'] or 0)
            agent.extra_used_seconds = target_used_secs - billed_sum
            agent.save(update_fields=["extra_used_seconds"])
        except (ValueError, TypeError):
            pass

    last_update_data = None
    if created_adjustment:
        from django.utils import timezone as dj_tz
        local_dt = dj_tz.localtime(created_adjustment.created_at)
        last_update_data = {
            "id": created_adjustment.id,
            "action": created_adjustment.action,
            "minutes_amount": created_adjustment.minutes_amount,
            "previous_allocated_minutes": created_adjustment.previous_allocated_minutes,
            "new_allocated_minutes": created_adjustment.new_allocated_minutes,
            "adjusted_by": request.user.username if request.user else "Admin",
            "note": created_adjustment.note or "",
            "created_at": local_dt.isoformat(),
            "date_display": local_dt.strftime("%d %b %Y"),
            "time_display": local_dt.strftime("%I:%M %p"),
            "datetime_display": local_dt.strftime("%d %b %Y, %I:%M %p"),
        }

    return Response({
        "status": "success",
        "message": f"Successfully updated minutes for '{agent.name}'.",
        "action": action,
        "allocated_minutes": agent.allocated_minutes,
        "used_minutes": agent.total_used_minutes,
        "remaining_minutes": agent.remaining_minutes,
        "is_exhausted": agent.is_minutes_exhausted,
        "last_minute_update": last_update_data,
    }, status=200)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sarvam_agent_minute_history_api(request, agent_slug=None, agent_id=None):
    """
    Returns date-wise minute addition/update history for a SarvamAgent.
    GET /api/sarvam/<slug>/minutes-history/ or /api/sarvam/agents/<id>/minutes-history/
    """
    is_admin = False
    if request.user.is_superuser:
        is_admin = True
    elif hasattr(request.user, 'profile') and request.user.profile and request.user.profile.role:
        perms = request.user.profile.role.permissions
        if perms.get('is_admin', False):
            is_admin = True
    if hasattr(request.user, 'profile') and request.user.profile and request.user.profile.custom_permissions:
        if request.user.profile.custom_permissions.get('is_admin', False):
            is_admin = True

    if not is_admin:
        return Response({"error": "Unauthorized. Only administrators can view minute update history."}, status=403)

    from conversations.models import SarvamAgent, SarvamAgentMinuteAdjustment
    from django.utils import timezone as dj_tz

    agent = None
    if agent_id is not None:
        agent = SarvamAgent.objects.filter(id=agent_id).first()
    if not agent and agent_slug:
        agent = SarvamAgent.objects.filter(slug=agent_slug).first()
    if not agent:
        return Response({"error": f"Agent '{agent_slug or agent_id}' not found."}, status=404)

    adjustments = (
        SarvamAgentMinuteAdjustment.objects.filter(agent=agent)
        .select_related("adjusted_by")
        .order_by("-created_at", "-id")[:200]
    )

    history = []
    for adj in adjustments:
        local_dt = dj_tz.localtime(adj.created_at) if adj.created_at else None
        history.append({
            "id": adj.id,
            "action": adj.action,
            "minutes_amount": adj.minutes_amount,
            "previous_allocated_minutes": adj.previous_allocated_minutes,
            "new_allocated_minutes": adj.new_allocated_minutes,
            "adjusted_by": adj.adjusted_by.username if adj.adjusted_by else "Admin",
            "note": adj.note or "",
            "created_at": local_dt.isoformat() if local_dt else None,
            "date_display": local_dt.strftime("%d %b %Y") if local_dt else "",
            "time_display": local_dt.strftime("%I:%M %p") if local_dt else "",
            "datetime_display": local_dt.strftime("%d %b %Y, %I:%M %p") if local_dt else "",
        })

    return Response({
        "status": "success",
        "agent": {
            "id": agent.id,
            "name": agent.name,
            "slug": agent.slug,
            "allocated_minutes": agent.allocated_minutes,
            "used_minutes": agent.total_used_minutes,
            "remaining_minutes": agent.remaining_minutes,
        },
        "total": len(history),
        "history": history,
    }, status=200)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sarvam_ai_token_usage_api(request):
    """
    Admin endpoint returning daily AI token usage breakdown and full history.
    GET /api/sarvam/ai-token-usage/?days=30
    """
    is_admin = False
    if request.user.is_superuser:
        is_admin = True
    elif hasattr(request.user, 'profile') and request.user.profile and request.user.profile.role:
        if request.user.profile.role.permissions.get('is_admin', False):
            is_admin = True
    if hasattr(request.user, 'profile') and request.user.profile and request.user.profile.custom_permissions:
        if request.user.profile.custom_permissions.get('is_admin', False):
            is_admin = True

    if not is_admin:
        return Response({"error": "Unauthorized. Only administrators can view AI token usage."}, status=403)

    try:
        days = max(1, min(int(request.GET.get("days", 30)), 365))
    except (ValueError, TypeError):
        days = 30

    from conversations.services.token_tracker import get_daily_ai_token_usage
    data = get_daily_ai_token_usage(days=days)
    return Response({"status": "success", **data}, status=200)


@api_view(["PATCH", "POST"])
@permission_classes([IsAuthenticated])
def sarvam_toggle_agent_active_api(request, agent_id=None, agent_slug=None):
    """
    Admin endpoint to toggle active/inactive status of a SarvamAgent.
    PATCH/POST /api/sarvam/agents/<id>/toggle/ or /api/sarvam/<slug>/toggle/
    """
    is_admin = False
    if request.user.is_superuser:
        is_admin = True
    elif hasattr(request.user, 'profile') and request.user.profile and request.user.profile.role:
        perms = request.user.profile.role.permissions
        if perms.get('is_admin', False):
            is_admin = True
    if hasattr(request.user, 'profile') and request.user.profile and request.user.profile.custom_permissions:
        if request.user.profile.custom_permissions.get('is_admin', False):
            is_admin = True

    if not is_admin:
        return Response({"error": "Unauthorized. Only administrators can change agent status."}, status=403)

    from conversations.models import SarvamAgent
    agent = None
    if agent_id is not None:
        try:
            agent = SarvamAgent.objects.filter(id=int(agent_id)).first()
        except (ValueError, TypeError):
            pass
    elif agent_slug:
        agent = SarvamAgent.objects.filter(slug=agent_slug).first()

    if not agent:
        req_id = (request.data or {}).get("agent_id") or (request.data or {}).get("id")
        req_slug = (request.data or {}).get("agent_slug") or (request.data or {}).get("slug")
        if req_id:
            try:
                agent = SarvamAgent.objects.filter(id=int(req_id)).first()
            except (ValueError, TypeError):
                pass
        elif req_slug:
            agent = SarvamAgent.objects.filter(slug=req_slug).first()

    if not agent:
        return Response({"error": "Sarvam agent not found."}, status=404)

    agent.is_active = not agent.is_active
    agent.save(update_fields=["is_active"])

    return Response({
        "status": "success",
        "agent_id": agent.id,
        "slug": agent.slug,
        "name": agent.name,
        "is_active": agent.is_active,
        "message": f"Agent '{agent.name}' is now {'Active' if agent.is_active else 'Inactive'}."
    }, status=200)


# ── SIMPLE PRODUCTION MAINTENANCE MODE SYSTEM APIs ──

@api_view(["POST", "GET"])
@permission_classes([AllowAny])
def system_maintenance_enable_api(request):
    """
    Simple API to ENABLE system maintenance mode.
    Disables call triggering and campaign buttons for all client dashboards.
    """
    from conversations.models import SystemMaintenanceConfig, SarvamCampaign
    config = SystemMaintenanceConfig.get_config()
    config.is_active = True
    config.save(update_fields=["is_active", "updated_at"])

    # Safely pause running dialer campaigns
    SarvamCampaign.objects.filter(status__in=["dialing", "running"]).update(status="paused")

    return Response({
        "status": "success",
        "maintenance_active": True,
        "message": "System Maintenance ENABLED. Call trigger & campaign buttons are now disabled for users."
    }, status=200)


@api_view(["POST", "GET"])
@permission_classes([AllowAny])
def system_maintenance_disable_api(request):
    """
    Simple API to DISABLE system maintenance mode.
    Re-enables call triggering and campaign buttons for all client dashboards.
    """
    from conversations.models import SystemMaintenanceConfig
    config = SystemMaintenanceConfig.get_config()
    config.is_active = False
    config.save(update_fields=["is_active", "updated_at"])

    return Response({
        "status": "success",
        "maintenance_active": False,
        "message": "System Maintenance DISABLED. All dashboard call features are now fully enabled!"
    }, status=200)


@api_view(["GET"])
@permission_classes([AllowAny])
def system_maintenance_status_api(request):
    """
    Simple API to return current maintenance status for dashboard polling.
    """
    from conversations.models import SystemMaintenanceConfig
    config = SystemMaintenanceConfig.get_config()
    return Response({
        "is_active": config.is_active,
        "maintenance_active": config.is_active,
        "message": config.message if config.is_active else ""
    }, status=200)


# ======================================================
# PUBLIC PER-AGENT CLIENT DEMO PORTAL & CALL APIS
# ======================================================

from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny

def sarvam_agent_demo_page(request, agent_slug):
    """
    Renders an isolated, client-facing public demo landing page for a specific Sarvam Voice AI Agent.
    Allows prospective clients to experience a live AI voice call without login or access to internal CRM data.
    """
    from conversations.models import SarvamAgent, SystemMaintenanceConfig
    from django.shortcuts import render

    slug = (agent_slug or "").strip()
    agent = SarvamAgent.objects.filter(slug=slug, is_active=True).first()
    if not agent:
        agent = SarvamAgent.objects.filter(slug__iexact=slug, is_active=True).first()

    if not agent:
        return render(request, "sarvam_agent_demo.html", {
            "error_mode": "not_found",
            "requested_slug": slug,
        }, status=404)

    m_config = SystemMaintenanceConfig.get_config()
    is_maintenance = bool(m_config.is_active)

    # Determine languages supported
    slug_lower = agent.slug.lower()
    languages = [
        {"code": "hi-IN", "label": "Hindi (हिंदी)", "default": True},
        {"code": "en-IN", "label": "English", "default": False},
    ]
    if "gujarati" in slug_lower or "guj" in slug_lower:
        languages.insert(0, {"code": "gu-IN", "label": "Gujarati (ગુજરાતી)", "default": True})
        languages[1]["default"] = False

    context = {
        "agent": agent,
        "agent_slug": agent.slug,
        "agent_name": agent.name,
        "demo_title": agent.display_demo_title,
        "demo_subtitle": agent.display_demo_subtitle,
        "demo_company": agent.display_demo_company,
        "demo_color": agent.demo_accent_color or "#0284c7",
        "agent_phone": agent.agent_phone or "+917965853278",
        "is_demo_active": agent.is_demo_active,
        "is_minutes_exhausted": getattr(agent, "is_minutes_exhausted", False),
        "is_maintenance": is_maintenance,
        "maintenance_message": m_config.message if is_maintenance else "",
        "languages": languages,
        "max_daily_calls": agent.demo_max_daily_calls_per_number or 3,
        "allow_playback": agent.demo_allow_recording_playback,
    }
    return render(request, "sarvam_agent_demo.html", context)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sarvam_agent_demo_trigger_call_api(request, agent_slug):
    """
    Public API: Triggers a live demo call from the Sarvam voice agent to the prospect's mobile phone.
    Includes rate-limiting (cooldown + max calls per day) and minute-exhaustion protection.
    """
    import re
    from datetime import timedelta
    from django.utils import timezone
    from conversations.models import SarvamAgent, SarvamCallRecord, SystemMaintenanceConfig
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService

    # 1. Maintenance Mode Check
    m_config = SystemMaintenanceConfig.get_config()
    if m_config.is_active:
        return Response({
            "status": "error",
            "error": m_config.message or "System is temporarily undergoing maintenance. Please try again in a few minutes.",
            "code": "MAINTENANCE"
        }, status=503)

    # 2. Agent Resolution
    slug = (agent_slug or "").strip()
    agent = SarvamAgent.objects.filter(slug=slug, is_active=True).first()
    if not agent:
        agent = SarvamAgent.objects.filter(slug__iexact=slug, is_active=True).first()

    if not agent:
        return Response({"status": "error", "error": "AI Voice Agent not found or inactive."}, status=404)

    if not agent.is_demo_active:
        return Response({
            "status": "error",
            "error": f"Public demo calls for {agent.name} are currently paused by the administrator."
        }, status=403)

    # 3. Minute Allocation Check
    if getattr(agent, "is_minutes_exhausted", False):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "error": f"The demo capacity for {agent.name} is currently full for today. Please contact our team for a live walkthrough."
        }, status=400)

    # 4. Input Parsing & Validation
    data = request.data or {}
    raw_phone = str(data.get("phone_number") or data.get("phone") or "").strip()
    candidate_name = str(data.get("name") or data.get("candidate_name") or "Demo Guest").strip()
    slug_lower = agent.slug.lower()
    default_lang = "gu-IN" if ("gujarati" in slug_lower or "guj" in slug_lower) else "hi-IN"
    language = str(data.get("language") or default_lang).strip()

    # Sanitize phone number (strip spaces, dashes, parentheses)
    clean_digits = re.sub(r"[^\d]", "", raw_phone)
    if not clean_digits:
        return Response({"status": "error", "error": "Phone number is required."}, status=400)

    # Validate phone length (10 digits for India mobile, or 10-15 digits international)
    if len(clean_digits) == 10:
        phone_e164 = f"+91{clean_digits}"
        phone_suffix = clean_digits
    elif len(clean_digits) == 11 and clean_digits.startswith("0"):
        phone_e164 = f"+91{clean_digits[1:]}"
        phone_suffix = clean_digits[1:]
    elif len(clean_digits) == 12 and clean_digits.startswith("91"):
        phone_e164 = f"+{clean_digits}"
        phone_suffix = clean_digits[2:]
    elif len(clean_digits) >= 10 and len(clean_digits) <= 15:
        phone_e164 = f"+{clean_digits}" if not raw_phone.startswith("+") else raw_phone
        phone_suffix = clean_digits[-10:]
    else:
        return Response({
            "status": "error",
            "error": "Please enter a valid 10-digit mobile number."
        }, status=400)

    # 5. Rate Limiting Protection (Anti-Spam & Cost Control)
    now = timezone.now()
    cooldown_window = now - timedelta(seconds=30)
    recent_call = SarvamCallRecord.objects.filter(
        sarvam_agent=agent,
        phone_number__endswith=phone_suffix,
        created_at__gte=cooldown_window
    ).first()

    if recent_call:
        return Response({
            "status": "error",
            "code": "COOLDOWN",
            "error": "A demo call was just initiated to this number. Please check your phone or wait 30 seconds before requesting another call."
        }, status=429)

    # Daily limit per phone number
    daily_window = now - timedelta(hours=24)
    daily_count = SarvamCallRecord.objects.filter(
        sarvam_agent=agent,
        phone_number__endswith=phone_suffix,
        created_at__gte=daily_window,
        is_demo_call=True
    ).count()

    max_calls = agent.demo_max_daily_calls_per_number or 3
    if daily_count >= max_calls:
        return Response({
            "status": "error",
            "code": "DAILY_LIMIT_REACHED",
            "error": f"You have reached the maximum daily demo calls ({max_calls}/{max_calls}) for this number. Contact our sales team for an extended consultation!"
        }, status=429)

    # 6. Extra variables for the bot prompt
    extra_vars = {
        "user_name": candidate_name,
    }

    # 7. Trigger the Outbound Call via Sarvam
    result = SarvamAgentService.trigger_outbound_call(
        phone_number=phone_e164,
        lead_id=0,
        customer_name=candidate_name,
        language=language,
        sarvam_agent=agent,
        extra_variables=extra_vars,
    )

    if isinstance(result, dict) and (result.get("code") == "MINUTES_EXHAUSTED" or result.get("status") == "error"):
        return Response({
            "status": "error",
            "code": "MINUTES_EXHAUSTED",
            "error": result.get("error") or "Demo capacity limit reached. Please contact support."
        }, status=400)

    attempt_id = result.get("attempt_id") if isinstance(result, dict) else None

    # 8. Record Demo Call
    rec = SarvamCallRecord.objects.create(
        sarvam_agent=agent,
        attempt_id=attempt_id,
        phone_number=phone_e164,
        candidate_name=candidate_name,
        language=language,
        status="DIALING",
        call_type="Demo Call",
        is_demo_call=True,
        applied_position=f"{agent.name} Demo",
        summary={"source": "Public Demo Link", "demo_slug": agent.slug},
    )

    caller_id = agent.agent_phone or "+917965853278"

    return Response({
        "status": "success",
        "call_id": rec.id,
        "attempt_id": attempt_id,
        "phone_number": phone_e164,
        "agent_phone": caller_id,
        "message": f"Calling {phone_e164} from our AI agent ({caller_id}). Please answer your phone!",
    }, status=200)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def sarvam_agent_demo_call_status_api(request, agent_slug, call_id):
    """
    Public API: Polls real-time status of a demo call.
    Returns status ('DIALING', 'RINGING', 'IN_PROGRESS', 'COMPLETED'), duration, and summary.
    """
    from conversations.models import SarvamAgent, SarvamCallRecord

    slug = (agent_slug or "").strip()
    agent = SarvamAgent.objects.filter(slug=slug, is_active=True).first()
    if not agent:
        agent = SarvamAgent.objects.filter(slug__iexact=slug, is_active=True).first()

    if not agent:
        return Response({"status": "error", "error": "Agent not found."}, status=404)

    rec = SarvamCallRecord.objects.filter(
        id=call_id,
        sarvam_agent=agent,
        is_demo_call=True
    ).first()

    if not rec:
        return Response({"status": "error", "error": "Demo call record not found."}, status=404)

    is_completed = rec.status in ["COMPLETED", "INTERVIEW", "INTERESTED", "CALLBACK", "NOT_INTERESTED", "LOST", "BUSY", "NO_ANSWER", "FAILED"]

    response_data = {
        "status": "success",
        "call_status": rec.status,
        "is_completed": is_completed,
        "duration_seconds": rec.duration_seconds,
        "phone_number": rec.phone_number,
        "candidate_name": rec.candidate_name,
    }

    if is_completed and agent.demo_allow_recording_playback:
        response_data["audio_url"] = rec.audio_url or None
        response_data["summary"] = rec.summary or {}
        if rec.transcript:
            response_data["has_transcript"] = True

    return Response(response_data, status=200)



@api_view(["POST"])
@permission_classes([AllowAny])
def dashboard_ai_copilot_api(request):
    """
    Dashboard AI Intelligence Copilot API.
    Resolves natural language queries regarding dashboard leads,
    appointments, bot metrics, and call performance.
    """
    user = request.user if (request.user and request.user.is_authenticated) else None
    
    # Try resolving user from JWT Authorization header if not authenticated in session
    auth_header = request.headers.get("Authorization", "")
    if not user and auth_header.startswith("Bearer "):
        token_str = auth_header.split(" ", 1)[1]
        try:
            from rest_framework_simplejwt.tokens import AccessToken
            from django.contrib.auth.models import User
            token = AccessToken(token_str)
            user_id = token.get("user_id")
            if user_id:
                user = User.objects.filter(id=user_id).first()
        except Exception:
            pass

    # Fallback: resolve user from username parameter if provided in request
    if not user:
        client_username = request.data.get("username")
        if client_username:
            from django.contrib.auth.models import User
            user = User.objects.filter(username=client_username).first()

    user_query = request.data.get("message") or request.data.get("query") or ""
    user_query = str(user_query).strip()

    if not user_query:
        return Response({"error": "Please provide a query message."}, status=400)

    history = request.data.get("history") or []
    agent_slug = request.data.get("agent_slug") or ""
    agent_name = request.data.get("agent_name") or ""
    screen_stats = request.data.get("screen_stats") or None

    from conversations.services.dashboard_ai_copilot import process_copilot_query
    result = process_copilot_query(
        user_query=user_query,
        user=user,
        history=history,
        current_agent_slug=agent_slug,
        current_agent_name=agent_name,
        screen_stats=screen_stats
    )

    return Response({
        "status": "success",
        "reply": result.get("reply", ""),
        "tools_used": result.get("tools_used", []),
        "username": user.username if user else "Executive"
    }, status=200)


# =====================================================================
# DAILY CAMPAIGN & TELEPHONY SUMMARY EMAIL APIs
# =====================================================================

@csrf_exempt
@api_view(["GET", "POST"])
def daily_summary_config_api(request):
    """
    API to view and update the Daily Campaign Summary Email configuration.
    GET  -> returns current config, recipients list, send_time, and status.
    POST -> updates is_enabled, recipient_emails, send_time.
    """
    from conversations.models import DailyCampaignSummaryConfig

    if request.user.is_authenticated and not request.user.is_staff and not request.user.is_superuser:
        return Response({"error": "Admin access required."}, status=403)

    config = DailyCampaignSummaryConfig.get_config()

    if request.method == "POST":
        data = request.data
        if "is_enabled" in data:
            config.is_enabled = bool(data.get("is_enabled"))
        if "recipient_emails" in data:
            config.recipient_emails = str(data.get("recipient_emails")).strip()
        if "send_time" in data:
            config.send_time = str(data.get("send_time")).strip()
        if "include_agent_minutes" in data:
            config.include_agent_minutes = bool(data.get("include_agent_minutes"))
        config.save()
        return Response({
            "status": "success",
            "message": "Daily summary email configuration updated successfully.",
            "config": {
                "is_enabled": config.is_enabled,
                "send_time": config.send_time,
                "recipients": config.get_clean_email_list(),
                "recipient_emails_raw": config.recipient_emails,
                "last_sent_date": str(config.last_sent_date) if config.last_sent_date else None,
            }
        }, status=200)

    return Response({
        "status": "success",
        "config": {
            "is_enabled": config.is_enabled,
            "send_time": config.send_time,
            "recipients": config.get_clean_email_list(),
            "recipient_emails_raw": config.recipient_emails,
            "last_sent_date": str(config.last_sent_date) if config.last_sent_date else None,
        }
    }, status=200)


@csrf_exempt
@api_view(["POST"])
def daily_summary_send_test_api(request):
    """
    Immediately triggers a test send of the daily summary email to verify delivery.
    Accepts optional {"recipient": "custom@mail.com"}.
    """
    from conversations.services.daily_summary_service import generate_and_send_daily_summary

    if request.user.is_authenticated and not request.user.is_staff and not request.user.is_superuser:
        return Response({"error": "Admin access required."}, status=403)

    custom_to = request.data.get("recipient") or request.data.get("email")
    custom_recipients = None
    if custom_to:
        custom_recipients = [str(custom_to).strip()]

    is_dummy = bool(request.data.get("dummy") or request.data.get("sample"))
    result = generate_and_send_daily_summary(force=True, custom_recipients=custom_recipients, dummy=is_dummy)
    status_code = 200 if result.get("status") == "success" else 400
    return Response(result, status=status_code)

