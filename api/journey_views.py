"""Journeys API (R36). Admin-only reports, never cached; one public beacon.

Public:
    POST journeys/collect/                  the kit's beacon (lib/journey.js): origin-checked,
                                            throttled, size-capped; bots, webdriver and staff are dropped
Admin:
    GET  journeys/overview/                 KPIs vs the previous period, daily series, channels,
                                            sources, campaigns, landing/exit pages, devices,
                                            countries, the stage ladder, insights
    GET  journeys/funnels/                  funnels (built from the business on first use)
    POST journeys/funnels/                  new funnel
    POST journeys/funnels/suggest/          rebuild the automatic funnels from the site
    GET  journeys/funnels/<id>/             its report (?breakdown=channel|device|country|landing|source|campaign)
    PUT  journeys/funnels/<id>/             change it (it is no longer rebuilt automatically)
    DELETE journeys/funnels/<id>/
    GET  journeys/flow/                     page-to-page flow (?mode=landing|from|converting&page=&depth=)
    GET  journeys/pages/                    every page's reading time, scroll, exits and conversion lift
    GET  journeys/visits/                   visits (?stage=&stopped=&converted=&page=…&offset=&order=recent)
    GET  journeys/visits/<sid>/             one visit, step by step
    GET  journeys/live/                     who is on the site now
    GET  journeys/settings/ · PUT           on/off, cookieless counting, retention, stage labels
Every report takes ?days= or ?from=&to= and the filters channel, source, campaign,
medium, device, browser, os, country, landing, in_app, converted, returning.
"""

import json

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import journeys as j


class JourneyCollectView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_throttles(self):
        from .throttles import SiteAwareScopedRateThrottle
        self.throttle_scope = "journeys"
        return [SiteAwareScopedRateThrottle()]

    def post(self, request):
        from .tracking_views import allowed_origin
        if not allowed_origin(request.META.get("HTTP_ORIGIN", "")):
            return Response({"detail": "origin"}, status=status.HTTP_403_FORBIDDEN)
        if int(request.META.get("CONTENT_LENGTH") or 0) > j.MAX_BODY or len(request.body) > j.MAX_BODY:
            return Response({"detail": "too large"}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        try:
            body = json.loads(request.body or b"{}")
        except ValueError:
            return Response({"detail": "json"}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(body, dict) or not isinstance(body.get("e"), list):
            return Response({"detail": "events"}, status=status.HTTP_400_BAD_REQUEST)
        ua = request.META.get("HTTP_USER_AGENT", "")
        from django.contrib.auth import get_user
        user = get_user(request._request) if hasattr(request._request, "session") else None
        staff = bool(user and user.is_authenticated and user.is_staff)
        if (not ua or j.BOT_RE.search(ua) or body.get("w")) and not body.get("verify"):
            return Response(status=status.HTTP_204_NO_CONTENT)
        if staff and not body.get("verify"):
            from .models import SiteSettings
            analytics = ((SiteSettings.objects.filter(pk=1).first() or SiteSettings()).data or {}).get("analytics") or {}
            if analytics.get("excludeAdmins", True) is not False:
                return Response(status=status.HTTP_204_NO_CONTENT)
        j.ingest(request, body)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _params(request):
    return {k: v for k, v in request.query_params.items()}


@method_decorator(never_cache, name="dispatch")
class JourneyOverviewView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(j.overview(_params(request)))


@method_decorator(never_cache, name="dispatch")
class JourneyFunnelsView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        from .models import JourneyFunnel
        if not JourneyFunnel.objects.exists():
            j.install_suggested()
        return Response({"funnels": [j.funnel_dict(f) for f in JourneyFunnel.objects.all()],
                         "events": sorted(j.EVENT_NAMES), "matchers": list(j.MATCH_KEYS[:-1])})

    def post(self, request):
        from django.utils.text import slugify

        from .models import JourneyFunnel
        errors, clean = j.validate_funnel(request.data)
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)
        base = slugify(clean["label"])[:50] or "funnel"
        key, n = base, 2
        while JourneyFunnel.objects.filter(key=key).exists():
            key, n = f"{base}-{n}", n + 1
        row = JourneyFunnel.objects.create(key=key, auto=False, position=JourneyFunnel.objects.count(), **clean)
        return Response(j.funnel_dict(row), status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name="dispatch")
class JourneyFunnelSuggestView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        from .models import JourneyFunnel
        created, updated = j.install_suggested()
        return Response({"created": created, "updated": updated, "funnels": [j.funnel_dict(f) for f in JourneyFunnel.objects.all()]})


@method_decorator(never_cache, name="dispatch")
class JourneyFunnelDetailView(APIView):
    permission_classes = [IsAdminUser]

    def _row(self, pk):
        from .models import JourneyFunnel
        return JourneyFunnel.objects.filter(pk=pk).first()

    def get(self, request, pk):
        row = self._row(pk)
        if not row:
            return Response(status=status.HTTP_404_NOT_FOUND)
        report = j.funnel_report({**j.funnel_dict(row), "window_days": row.window_days}, _params(request),
                                 request.query_params.get("breakdown", ""))
        report["funnel"] = j.funnel_dict(row)
        return Response(report)

    def put(self, request, pk):
        row = self._row(pk)
        if not row:
            return Response(status=status.HTTP_404_NOT_FOUND)
        errors, clean = j.validate_funnel({**j.funnel_dict(row), **(request.data if isinstance(request.data, dict) else {})})
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)
        for k, v in clean.items():
            setattr(row, k, v)
        row.auto = False
        if isinstance(request.data, dict) and isinstance(request.data.get("position"), int):
            row.position = request.data["position"]
        row.save()
        return Response(j.funnel_dict(row))

    def delete(self, request, pk):
        row = self._row(pk)
        if not row:
            return Response(status=status.HTTP_404_NOT_FOUND)
        row.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(never_cache, name="dispatch")
class JourneyFlowView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(j.flow(_params(request)))


@method_decorator(never_cache, name="dispatch")
class JourneyPagesView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(j.pages(_params(request)))


@method_decorator(never_cache, name="dispatch")
class JourneyVisitsView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(j.visit_list(_params(request)))


@method_decorator(never_cache, name="dispatch")
class JourneyVisitDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, sid):
        data = j.visit_detail(sid)
        if data is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(data)


@method_decorator(never_cache, name="dispatch")
class JourneyLiveView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(j.live())


@method_decorator(never_cache, name="dispatch")
class JourneySettingsView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response({**j.settings_data(), "health": j.health()})

    def put(self, request):
        from django.db import transaction

        from .models import SiteSettings
        from .tracking_views import _audit
        data = request.data if isinstance(request.data, dict) else {}
        merged = {**j.settings_data(), **data}
        errors = j.validate_settings(merged)
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            row, _ = SiteSettings.objects.select_for_update().get_or_create(pk=1)
            site = row.data or {}
            site["journeys"] = {k: merged[k] for k in j.DEFAULTS}
            row.data = site
            row.save()
        _audit(request, "journeys_settings", "journeys", {k: merged[k] for k in ("enabled", "cookieless", "retentionDays", "stepRetentionDays")})
        return Response({**j.settings_data(), "health": j.health()})
