"""Código de autenticação (HMAC) do certificado e da declaração do discente e a verificação
pública em /verificarDeclaracao.

- O certificado do discente imprimia o id da indicação como código, e esse código não passava na
  verificação. Agora ele usa o mesmo código da declaração.
- A verificação montava o HMAC com UPPER(titulo), e a geração usa o título como está gravado.
  Com título em letras mistas, um documento verdadeiro aparecia como inválido.
- O certificado de 2018 (cadastro_geral) não tem como ser verificado e sai sem código.

Rodar a partir de app/: pytest test_codigo_autenticacao.py -v
"""
import re

import pytest
from flask.sessions import SecureCookieSessionInterface

import pesquisa as P

TITULO = 'Estudo de Caso em Ciência de Dados'  # letras mistas, de propósito
GESTORES = ([('pro-reitor',), ('coordenador',)], 2)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(P.app, 'session_interface', SecureCookieSessionInterface())
    monkeypatch.setattr(P.limiter, 'enabled', False)
    return P.app.test_client()


@pytest.fixture
def overlay(monkeypatch):
    """Captura o que iria para a Lambda que gera o PDF."""
    chamadas = []
    monkeypatch.setattr(P, 'invocar_declaracao_overlay', lambda **k: chamadas.append(k) or 'PDF')
    return chamadas


def link_assinado(id_indicacao):
    with P.app.test_request_context():
        return P.token_documento_discente(id_indicacao)


def linha_verificacao(id_indicacao, titulo=TITULO):
    """Linha da consulta do discente em /verificarDeclaracao (título original por último)."""
    return ('Maria', '123.456.789-01', titulo.upper(), '01/03/2024', '28/02/2025', 'PROF A',
            id_indicacao, titulo)


def verificar(client, monkeypatch, id_doc, codigo, linha):
    def select(consulta, tipo=0, valores=()):
        if 'indicacoes.id=%s' in consulta:
            return ([linha], 1)
        return ([], 0)
    monkeypatch.setattr(P, 'executarSelect2', select)
    return client.post('/verificarDeclaracao', data={'id_projeto': str(id_doc), 'codigo': codigo}).get_data(as_text=True)


def test_certificado_do_discente_traz_o_codigo_hmac_e_nao_o_id(client, monkeypatch, overlay):
    linha = ('Maria', '123.456.789-01', 'PIBIC', 'BOLSISTA', 'PROF A', TITULO, 20,
             '01/03/2024', '28/02/2025', 1040)
    monkeypatch.setattr(P, 'executarSelect2', lambda *a, **k: (linha, 1))
    monkeypatch.setattr(P, 'executarSelect', lambda *a, **k: GESTORES)
    assert client.get(f'/discente/meuCertificado?t={link_assinado(7)}').get_data(as_text=True) == 'PDF'
    codigo = overlay[0]['identificador']
    assert codigo != '7'
    assert re.fullmatch(r'[0-9a-f]{64}', codigo)
    assert codigo == P.gerar_codigo_auth('7', TITULO, 'declaracao_discente')
    assert overlay[0]['id_ref'] == '7'


def test_codigo_do_certificado_passa_na_verificacao(client, monkeypatch):
    codigo = P.gerar_codigo_auth('7', TITULO, 'declaracao_discente')
    html = verificar(client, monkeypatch, 7, codigo, linha_verificacao(7))
    assert 'Documento Autêntico' in html
    assert 'ESTUDO DE CASO EM CIÊNCIA DE DADOS' in html  # exibido em maiúsculas
    assert '***.456.789-**' in html


def test_codigo_de_outro_documento_e_recusado(client, monkeypatch):
    codigo = P.gerar_codigo_auth('8', TITULO, 'declaracao_discente')
    html = verificar(client, monkeypatch, 7, codigo, linha_verificacao(7))
    assert 'Documento Autêntico' not in html


def test_codigo_gerado_com_titulo_em_maiusculas_nao_vale_para_titulo_misto(client, monkeypatch):
    """A verificação usa o título gravado, o mesmo da geração."""
    codigo = P.gerar_codigo_auth('7', TITULO.upper(), 'declaracao_discente')
    html = verificar(client, monkeypatch, 7, codigo, linha_verificacao(7))
    assert 'Documento Autêntico' not in html


def test_declaracao_do_discente_passa_na_verificacao(client, monkeypatch, overlay):
    linha = ('Maria', '123.456.789-01', 0, 'PIBIC', 'PROF A', TITULO, 20,
             '01/03/2024', '28/02/2025', 7)
    monkeypatch.setattr(P, 'executarSelect2', lambda *a, **k: (linha, 1))
    assert client.get(f'/discente/minhaDeclaracao2019?t={link_assinado(7)}').get_data(as_text=True) == 'PDF'
    html = verificar(client, monkeypatch, 7, overlay[0]['identificador'], linha_verificacao(7))
    assert 'Documento Autêntico' in html


def test_certificado_2018_sai_sem_codigo(client, monkeypatch, overlay):
    linha = ('Maria', '123.456.789-01', 'BOLSISTA', 'PIBIC', 'PROF A', TITULO, 20,
             '01/03/2018', '28/02/2019', 1040)
    monkeypatch.setattr(P, 'executarSelect2', lambda *a, **k: (linha, 1))
    monkeypatch.setattr(P, 'executarSelect', lambda *a, **k: GESTORES)
    assert client.get('/discente/meuCertificado2018?token=abc123').get_data(as_text=True) == 'PDF'
    assert overlay[0]['identificador'] == ''
    assert overlay[0]['id_ref'] == 'abc123'
