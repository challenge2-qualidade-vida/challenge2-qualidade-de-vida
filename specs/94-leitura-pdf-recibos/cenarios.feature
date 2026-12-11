# language: pt

Funcionalidade: Leitura do PDF dos recibos
  Como pessoa usuária do EconoMIA
  Quero enviar o PDF da minha nota fiscal
  Para não precisar tirar um print da nota que recebi por e-mail

  Cenário: PDF da nota é lido como a foto
    Dado um PDF de nota fiscal com uma página
    Quando o worker processar o PDF
    Então a primeira página deve ser lida pelo mesmo caminho da foto
    E a imagem intermediária deve ser apagada no fim

  Cenário: Só a primeira página entra na leitura
    Dado um PDF de nota fiscal com três páginas
    Quando o worker processar o PDF
    Então só a primeira página deve virar imagem

  Cenário: PDF que não abre termina com uma mensagem clara
    Dado um arquivo "nota.pdf" corrompido
    Quando o worker processar o PDF
    Então o documento deve ficar com a situação "falhou"
    E a mensagem deve pedir outro PDF ou a foto da nota
