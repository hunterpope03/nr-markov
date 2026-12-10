import gzip
import json
import typing

import httpx
import pydantic
import stomp


class NetworkRailRealTimeClient:
    HOST = "publicdatafeeds.networkrail.co.uk"
    PORT = 61618

    MOVEMENT_TOPIC = typing.Literal["ALL_TOC", "FREIGHT", "GENERAL"]
    TD_TOPIC = typing.Literal[
        "SE_SIG",
        "SW_SIG",
        "LNE_NE_SIG",
        "MC_EM_SIG",
        "LNE_GN_SIG",
        "LNW_LC_SIG",
        "LNW_C_SIG",
        "LNW_WMC_SIG",
        "WCS_SIG",
        "ANG_SIG",
        "KENT_MCC_SIG",
        "SUSS_SIG",
        "WESS_SIG",
        "WTV_SIG",
        "WWC_SIG",
        "WWM_SIG",
    ]
    TSR_TOPIC = typing.Literal[
        "ANG",
        "WEST",
        "KENT_SUSS",
        "WESS",
        "SCOT",
        "LNE_S",
        "LNE_C",
        "LNE_N",
        "LNW_S",
        "LNW_N",
        "EM",
    ]

    def __init__(self, username: str, password: str) -> None:
        self.username = username
        self.password = password

        self.reset_connection()

    def reset_connection(self) -> None:
        self.stomp_connection = stomp.connect.StompConnection12(
            [(self.HOST, self.PORT)],
            reconnect_attempts_max = 1,
            timeout = 10,
            heartbeats = (10000, 10000),
        )

    def __enter__(self) -> "NetworkRailRealTimeClient":
        self.startup()
        return self

    def __exit__(self, *args: object) -> None:
        self.shutdown()

    def startup(self) -> None:
        if not self.stomp_connection.is_connected():
            self.stomp_connection.connect(self.username, self.password, True)

    def shutdown(self) -> None:
        if self.stomp_connection.is_connected():
            self.stomp_connection.disconnect()

    def subscribe_to_movement_feed(self, topic: MOVEMENT_TOPIC, id: str) -> None:
        self.startup()
        self.stomp_connection.subscribe(f"/topic/TRAIN_MVT_{topic}", id)

    def subscribe_to_movement_toc_feed(self, toc: str, id: str) -> None:
        self.startup()
        self.stomp_connection.subscribe(f"/topic/TRAIN_MVT_{toc}_TOC", id)

    def subscribe_to_td_feed(self, topic: TD_TOPIC, id: str) -> None:
        self.startup()
        self.stomp_connection.subscribe(f"/topic/TD_{topic}_AREA", id)

    def subscribe_to_tsr_feed(self, topic: TSR_TOPIC, id: str) -> None:
        self.startup()
        self.stomp_connection.subscribe(f"/topic/TSR_{topic}_ROUTE", id)

    def subscribe_to_vstp_feed(self, id: str) -> None:
        self.startup()
        self.stomp_connection.subscribe("/topic/VSTP_ALL", id)

    def subscribe_to_rtppm_feed(self, id: str) -> None:
        self.startup()
        self.stomp_connection.subscribe("/topic/RTPPM_ALL", id)


class CorpusEntry(pydantic.BaseModel): 
    NLC: int
    STANOX: str | None
    TIPLOC: str | None
    ALPHA: str | None = pydantic.Field(..., alias = "3ALPHA")
    UIC: str | None
    NLCDESC: str
    NLCDESC16: str | None


class Corpus(pydantic.BaseModel): 
    TIPLOCDATA: list[CorpusEntry]


class SmartEntry(pydantic.BaseModel): 
    STEPTYPE: str
    FROMBERTH: str | None
    TOBERTH: str | None
    STANOX: str
    EVENT: str | None
    PLATFORM: str | None
    TOLINE: str | None
    BERTHOFFSET: str
    ROUTE: str | None
    FROMLINE: str | None
    TD: str | None
    COMMENT: str
    STANME: str | None


class Smart(pydantic.BaseModel): 
    BERTHDATA: list[SmartEntry]


class NetworkRailStaticClient:
    SCHEDULE_FULL_URL = "https://publicdatafeeds.networkrail.co.uk/ntrod/CifFileAuthenticate?type=CIF_ALL_FULL_DAILY&day=toc-full"
    CORPUS_URL = "https://publicdatafeeds.networkrail.co.uk/ntrod/SupportingFileAuthenticate?type=CORPUS"
    SMART_URL = "https://publicdatafeeds.networkrail.co.uk/ntrod/SupportingFileAuthenticate?type=SMART"

    FOLLOW_REDIRECTS = True

    def __init__(self, username: str, password: str) -> None:
        self.username = username
        self.password = password

        self._basic_auth = httpx.BasicAuth(self.username, self.password)
        self._async_client: httpx.AsyncClient

    async def __aenter__(self) -> "NetworkRailStaticClient":
        await self.startup()
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.shutdown()

    async def startup(self) -> None:
        if not hasattr(self, "_async_client") or self._async_client.is_closed:
            self._async_client = httpx.AsyncClient(
                auth = self._basic_auth,
                follow_redirects = self.FOLLOW_REDIRECTS,
            )

    async def shutdown(self) -> None:
        if not self._async_client.is_closed:
            await self._async_client.aclose()

    async def get_corpus(self) -> Corpus:
        await self.startup()

        response = await self._async_client.get(self.CORPUS_URL)
        response.raise_for_status()

        response_dict = self._decode_gzip_json(response.content)
        corpus = Corpus(**response_dict)

        for entry in corpus.TIPLOCDATA: 
            entry_dict = entry.model_dump()
            for key, value in entry_dict.items(): 
                if isinstance(value, str) and not value.strip(): 
                    setattr(entry, key, None)

        return Corpus.model_validate(corpus)

    async def get_smart(self) -> Smart:
        await self.startup()

        response = await self._async_client.get(self.SMART_URL)
        response.raise_for_status()

        response_dict = self._decode_gzip_json(response.content)

        for entry in response_dict["BERTHDATA"]:
            for key, value in entry.items():
                if isinstance(value, str) and not value.strip():
                    entry[key] = None

        smart = Smart(**response_dict)
        return Smart.model_validate(smart)

    @staticmethod
    def _decode_gzip_json(content: bytes) -> typing.Any:
        return json.loads(gzip.decompress(content).decode())
