"""Cliente da Calculadora de Tributos da Receita Federal (calculadora-rtc-regime-regular).

Só usa a biblioteca padrão. A calculadora roda localmente (perfil offline):
    java -Dspring.profiles.active=offline -jar target/api-regime-geral.jar
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache

URL_PADRAO = os.environ.get("CALCULADORA_RTC_URL", "http://localhost:8080/api/calculadora")


class ErroCalculadora(RuntimeError):
    pass


@dataclass
class ResultadoItem:
    """CBS e IBS de um item, como a calculadora oficial devolveu."""

    estado: str  # CALCULADO, CALCULO_SIMULADO, INCONSISTENCIA_ENTRADA, ...
    vBC: Decimal = Decimal("0")
    vCBS: Decimal = Decimal("0")
    vIBSUF: Decimal = Decimal("0")
    vIBSMun: Decimal = Decimal("0")
    pCBS: Decimal = Decimal("0")
    pIBSUF: Decimal = Decimal("0")
    pIBSMun: Decimal = Decimal("0")
    memoria: dict = field(default_factory=dict)
    erros: list = field(default_factory=list)

    @property
    def vIBS(self) -> Decimal:
        return self.vIBSUF + self.vIBSMun

    @property
    def total(self) -> Decimal:
        return self.vCBS + self.vIBS

    @property
    def ok(self) -> bool:
        return self.estado in ("CALCULADO", "CALCULO_SIMULADO")


class Calculadora:
    def __init__(self, url: str = URL_PADRAO, timeout: float = 30):
        self.url = url.rstrip("/")
        self.timeout = timeout

    # --- HTTP -----------------------------------------------------------------------------
    def _req(self, metodo: str, caminho: str, corpo: dict | None = None, params: dict | None = None):
        url = f"{self.url}/{caminho.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(url, data=dados, method=metodo)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode(), parse_float=Decimal)
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace")
            try:
                det = json.loads(texto)
                msg = det.get("detail") or det.get("title") or texto
            except ValueError:
                msg = texto
            raise ErroCalculadora(f"{metodo} {caminho} -> HTTP {e.code}: {msg}") from None
        except urllib.error.URLError as e:
            raise ErroCalculadora(
                f"Não consegui falar com a calculadora em {self.url} ({e.reason}). "
                "Ela está rodando? Veja scripts/subir_calculadora.sh"
            ) from None

    # --- Consultas ------------------------------------------------------------------------
    def versao(self) -> dict:
        return self._req("GET", "dados-abertos/versao")

    @lru_cache(maxsize=None)
    def classificacao(self, cclasstrib: str, data: str) -> dict:
        return self._req(
            "GET", f"dados-abertos/classificacoes-tributarias/cbs-ibs/class-trib/{cclasstrib}", params={"data": data}
        )

    @lru_cache(maxsize=None)
    def ncm(self, ncm: str, data: str) -> dict:
        return self._req("GET", "dados-abertos/ncm", params={"ncm": ncm, "data": data})

    @lru_cache(maxsize=None)
    def nbs(self, nbs: str, data: str) -> dict:
        return self._req("GET", "dados-abertos/nbs", params={"nbs": nbs, "data": data})

    # --- Base de cálculo ------------------------------------------------------------------
    def base_nfe(self, ano: int, tipo_documento: int, v_prod: float, v_icms: float = 0, v_pis: float = 0,
                 v_cofins: float = 0) -> Decimal:
        r = self._req("POST", "base-calculo/base-calculo-unificada", {
            "anoFatoGerador": ano, "tipoDocumento": tipo_documento, "natureza": "bem",
            "vProd": _dec(v_prod), "vICMS": _dec(v_icms), "vPIS": _dec(v_pis), "vCOFINS": _dec(v_cofins),
        })
        return Decimal(str(r["baseRG"]))

    def base_nfse(self, ano: int, v_serv: float, v_iss: float = 0, v_pis: float = 0, v_cofins: float = 0) -> Decimal:
        r = self._req("POST", "base-calculo/base-calculo-unificada-nfse", {
            "anoFatoGerador": ano, "opSimpNac": 1, "situacao": "comum",
            "vServ": _dec(v_serv), "vISSQN": _dec(v_iss), "vPIS": _dec(v_pis), "vCOFINS": _dec(v_cofins),
        })
        if r.get("erros"):
            raise ErroCalculadora(f"Base NFS-e: {r['erros']}")
        return Decimal(str(r["baseRG"]))

    # --- Cálculo de CBS/IBS -----------------------------------------------------------------
    def calcular(self, ano: int, uf: str, municipio: int, itens: list[dict], aliquotas: dict | None) -> list[ResultadoItem]:
        """Calcula vários itens de uma vez pelo endpoint com observabilidade.

        Cada item: {"ncm" ou "nbs", "cst", "cClassTrib", "baseCalculo", "quantidade", "unidade"}.
        `aliquotas`: {"cbs", "ibsEstadual", "ibsMunicipal"} (obrigatório a partir de 2027,
        proibido em 2026, quando a calculadora usa as alíquotas oficiais do banco).
        """
        corpo_itens = []
        for i, it in enumerate(itens, start=1):
            c = {"numero": i, "cst": it["cst"], "cClassTrib": it["cClassTrib"],
                 "baseCalculo": _dec(it["baseCalculo"])}
            if it.get("ncm"):
                c.update(ncm=it["ncm"], quantidade=it.get("quantidade", 1), unidade=it.get("unidade", "UN"))
            else:
                c["nbs"] = it["nbs"]
            if aliquotas:
                c["aliquotasNominais"] = {k: _dec(v) for k, v in aliquotas.items()}
            corpo_itens.append(c)
        corpo = {
            "id": f"simulador-{ano}",
            "versao": "1.0.0",
            "dhFatoGerador": f"{ano}-06-15T10:00:00-03:00",
            "municipio": municipio,
            "uf": uf,
            "itens": corpo_itens,
        }
        r = self._req("POST", "observabilidade/regime-geral", corpo)
        return [_ler_item(o) for o in sorted(r["objetos"], key=lambda o: o["nObj"])]


def _dec(v) -> float:
    # A calculadora valida no máximo 2 casas em valores monetários e 4 em alíquotas.
    return float(Decimal(str(v)).quantize(Decimal("0.0001")))


def _ler_item(o: dict) -> ResultadoItem:
    estado = o.get("estadoItem", "CALCULADO")
    if o.get("erros"):
        return ResultadoItem(estado=estado, erros=o["erros"])
    g = o["tribCalc"]["IBSCBS"]
    gi = g["gIBSCBS"]
    D = lambda x: Decimal(str(x))  # noqa: E731
    return ResultadoItem(
        estado=estado,
        vBC=D(gi["vBC"]),
        vCBS=D(gi["gCBS"]["vCBS"]),
        vIBSUF=D(gi["gIBSUF"]["vIBSUF"]),
        vIBSMun=D(gi["gIBSMun"]["vIBSMun"]),
        pCBS=D(gi["gCBS"].get("gRed", {}).get("pAliqEfet", gi["gCBS"]["pCBS"])),
        pIBSUF=D(gi["gIBSUF"].get("gRed", {}).get("pAliqEfet", gi["gIBSUF"]["pIBSUF"])),
        pIBSMun=D(gi["gIBSMun"].get("gRed", {}).get("pAliqEfet", gi["gIBSMun"]["pIBSMun"])),
        memoria=g.get("memoriaCalculo", {}),
    )
