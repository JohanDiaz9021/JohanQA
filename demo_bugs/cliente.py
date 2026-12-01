"""Cliente HTTP mínimo (estilo `requests`) sobre el cliente de pruebas de Flask.

Las pruebas que escribe el agente usan esta interfaz: api.get / api.post / api.put / api.delete / api.patch, que
devuelven un objeto con .status_code, .json(), .text y .headers. Así el código generado se parece al que un QA
escribiría contra una API real, pero corre sin servidor ni red.
"""

from __future__ import annotations


class Respuesta:
    def __init__(self, respuesta_flask):
        self.status_code = respuesta_flask.status_code
        self.text = respuesta_flask.get_data(as_text=True)
        self.headers = dict(respuesta_flask.headers)
        self._json = respuesta_flask.get_json(silent=True)

    def json(self):
        if self._json is None:
            raise ValueError("La respuesta no tiene un cuerpo JSON válido")
        return self._json


class Api:
    def __init__(self, cliente_flask):
        self._cliente = cliente_flask

    def _enviar(self, metodo: str, url: str, json=None, headers=None, params=None) -> Respuesta:
        llamar = getattr(self._cliente, metodo)
        return Respuesta(llamar(url, json=json, headers=headers or {}, query_string=params))

    def get(self, url, headers=None, params=None):
        return self._enviar("get", url, None, headers, params)

    def post(self, url, json=None, headers=None, params=None):
        return self._enviar("post", url, json, headers, params)

    def put(self, url, json=None, headers=None, params=None):
        return self._enviar("put", url, json, headers, params)

    def patch(self, url, json=None, headers=None, params=None):
        return self._enviar("patch", url, json, headers, params)

    def delete(self, url, headers=None, params=None):
        return self._enviar("delete", url, None, headers, params)
