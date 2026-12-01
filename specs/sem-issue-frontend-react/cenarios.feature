# language: pt
Funcionalidade: Frontend da EconoMIA em React com o visual atual
  Como pessoa que quer entender os gastos e aproveitar o que comprou
  Quero usar o site aprovado pelo grupo, ligado ao backend
  Para enviar recibos, pedir receitas e verificar alegações

  Cenário: Erro da API em Problem Details
    Dado que a API responde com "application/problem+json" e o detalhe "A verificação está indisponível agora."
    Quando eu verifico uma alegação
    Então a tela mostra "A verificação está indisponível agora."

  Cenário: Só o login é falso
    Dado que o backend ainda não tem as rotas "/api/v1/auth"
    Quando eu entro com qualquer e-mail e senha
    Então a sessão abre sem chamar o servidor
    E as outras telas chamam a API de verdade

  Cenário: Sessão expirada é renovada sem a pessoa perceber
    Dado que o token de acesso venceu
    Quando o site chama a API e recebe 401
    Então ele pede um novo token em "/api/v1/auth/renovar" e repete a chamada
