local MENUS = {
  "^pactl$", "^PulseAudio Volume Control$", "Volume Control", "^GNOME Settings$",
  "^GNOME Shell", "^Cinnamon", "^MATE", "^Plasma PA$", "^plasmashell$", "^COSMIC", "^cosmic%-",
}

local clientes = ObjectManager { Interest { type = "client" } }
local nos = ObjectManager {
  Interest { type = "node", Constraint { "media.class", "matches", "Audio/*", type = "pw" } },
}
local fluxos = ObjectManager {
  Interest { type = "node", Constraint { "media.class", "matches", "Stream/*/Audio", type = "pw" } },
}
local metadados = ObjectManager {
  Interest { type = "metadata", Constraint { "metadata.name", "=", "default" } },
}
local CONVERSA = "hefesto.conversa"
local ditos = {}
local usados = {}
local bases = {}
local dono_da_placa = {}
local regras_de_acesso = Conf.get_section_as_json ("access.rules")

local function e_menu (props)
  for _, chave in ipairs { "application.name", "application.process.binary" } do
    local nome = tostring (props[chave] or "")
    for _, molde in ipairs (MENUS) do
      if nome:find (molde) then
        return true
      end
    end
  end
  return false
end

local function e_da_casa (props)
  return props["client.api"] ~= "pipewire-pulse" or props["hefesto.interno"] ~= nil
end

local function sem_restricao (acesso)
  return acesso == "unrestricted" or acesso == "default"
end

local function base_de_agora (cliente)
  local props = cliente.properties
  local isento = e_da_casa (props) and (props["hefesto.interno"] ~= nil or not e_menu (props))
  if isento or not sem_restricao (props["pipewire.access"]) then
    return nil
  end
  for _, chave in ipairs { "pipewire.client.access", "pipewire.access.effective" } do
    if props[chave] ~= nil and not sem_restricao (props[chave]) then
      return nil
    end
  end
  for _, chave in ipairs { "pipewire.sec.flatpak", "pipewire.snap.id", "pipewire.access.portal.app_id" } do
    if props[chave] ~= nil then
      return nil
    end
  end
  if regras_de_acesso == nil then
    return "all"
  end
  props["access"] = props["pipewire.access"]
  local com_regra = JsonUtils.match_rules_update_properties (regras_de_acesso, props)
  if com_regra["permission_manager_name"] ~= nil or not sem_restricao (com_regra["access"]) then
    return nil
  end
  return com_regra["default_permissions"] or "all"
end

local function base_do_cliente (cliente)
  local dono = cliente["bound-id"]
  local base = base_de_agora (cliente)
  if bases[dono] == nil then
    bases[dono] = base or false
  end
  return base and bases[dono] or nil
end

local function marca_no_nome (props)
  return tostring (props["node.name"] or ""):upper ():match ("APARELHO%u+")
end

local function da_placa (props, classe)
  local nome = tostring (props["node.name"] or "")
  return props["media.class"] == classe and nome:find ("^alsa_") ~= nil
      and nome:lower ():find ("dualsense") ~= nil and nome:find ("HEFESTO") == nil
end

local function casar_as_placas (placas, sons)
  local origem = {}
  for fluxo in fluxos:iterate () do
    local props = fluxo.properties
    local som = sons[tostring (props["target.object"])]
    if som and props["node.link-group"] and props["media.class"] == "Stream/Input/Audio" then
      origem[props["node.link-group"]] = som
    end
  end
  local vivas = {}
  for _, placa in pairs (placas) do
    vivas[placa.aparelho] = dono_da_placa[placa.aparelho]
  end
  for fluxo in fluxos:iterate () do
    local props = fluxo.properties
    local placa = placas[tostring (props["target.object"])]
    if placa and props["media.class"] == placa.fluxo then
      vivas[placa.aparelho] = props["hefesto.controle"] or marca_no_nome (props)
          or origem[props["node.link-group"]] or vivas[placa.aparelho]
    end
  end
  dono_da_placa = vivas
end

local function e_haptica (nome)
  return nome:find ("^hefesto_haptica_") ~= nil or nome:find ("^alsa_output%..*HEFESTO") ~= nil
end

local function retrato ()
  local r = { crus = {}, vozes = {}, caixas = {}, canais = {}, tatos = {},
              hapticas = {}, placas = {}, microfones = {}, pecas = {} }
  local placas, sons = {}, {}
  for no in nos:iterate () do
    local props = no.properties
    local nome = tostring (props["node.name"] or "")
    local serial = tostring (props["object.serial"])
    local id = no["bound-id"]
    local voz = nome:match ("^hefesto_mic_voz_(.+)$")
    local cru = nome:match ("^hefesto_mic_(.+)$")
    local som = nome:match ("^hefesto_som_(.+)$")
    local saida = da_placa (props, "Audio/Sink")
    if voz then
      r.vozes[voz] = true
    elseif cru then
      r.crus[id] = cru
      r.canais[cru] = true
      table.insert (r.pecas, id)
    elseif som then
      r.caixas[som] = true
      sons[nome], sons[serial] = som, som
    elseif e_haptica (nome) then
      table.insert (r.hapticas, id)
      table.insert (r.pecas, id)
    elseif saida or da_placa (props, "Audio/Source") then
      local aparelho = tostring (props["device.id"] or nome)
      local placa = { aparelho = aparelho, fluxo = saida and "Stream/Output/Audio" or "Stream/Input/Audio" }
      placas[nome], placas[serial] = placa, placa
      local lista = saida and r.placas or r.microfones
      lista[id] = aparelho
      table.insert (r.pecas, id)
    end
  end
  casar_as_placas (placas, sons)
  for fluxo, uso in pairs (usados) do
    if uso.tato then
      r.tatos[fluxo] = uso.cliente
      table.insert (r.pecas, fluxo)
    end
  end
  return r
end

local function o_que_some (r, props)
  local some = {}
  for id, aparelho in pairs (r.microfones) do
    if r.canais[dono_da_placa[aparelho]] then
      some[id] = true
    end
  end
  for id, marca in pairs (r.crus) do
    if r.vozes[marca] then
      some[id] = true
    end
  end
  if e_menu (props) then
    for _, id in ipairs (r.hapticas) do
      some[id] = true
    end
    for id, aparelho in pairs (r.placas) do
      if r.caixas[dono_da_placa[aparelho]] then
        some[id] = true
      end
    end
    for id, _ in pairs (r.tatos) do
      some[id] = true
    end
  end
  return some
end

local function acertar (cliente, r)
  local dono = cliente["bound-id"]
  local base = base_do_cliente (cliente)
  if base == nil then
    return
  end
  local some = o_que_some (r, cliente.properties)
  for fluxo, uso in pairs (usados) do
    if uso.cliente == dono then
      some[uso.no] = nil
      some[fluxo] = nil
    end
  end
  local antes = ditos[dono] or {}
  local agora = {}
  local mudou = {}
  for _, id in ipairs (r.pecas) do
    agora[id] = some[id] and "-" or base
    if antes[id] ~= agora[id] then
      mudou[id] = agora[id]
    end
  end
  ditos[dono] = agora
  if next (mudou) ~= nil then
    cliente:update_permissions (mudou)
  end
end

local function acertar_todos ()
  local r = retrato ()
  for cliente in clientes:iterate () do
    acertar (cliente, r)
  end
end

clientes:connect ("object-added", function (_, cliente)
  acertar (cliente, retrato ())
end)
clientes:connect ("object-removed", function (_, cliente)
  ditos[cliente["bound-id"]] = nil
  bases[cliente["bound-id"]] = nil
end)
nos:connect ("object-added", acertar_todos)
nos:connect ("object-removed", acertar_todos)

fluxos:connect ("object-added", function (_, fluxo)
  local props = fluxo.properties
  if props["hefesto.controle"] or marca_no_nome (props) or props["node.link-group"] then
    acertar_todos ()
  end
end)
fluxos:connect ("object-removed", function (_, fluxo)
  if usados[fluxo["bound-id"]] then
    usados[fluxo["bound-id"]] = nil
    acertar_todos ()
  end
end)

local function e_conversa (fluxo)
  for metadado in metadados:iterate () do
    if metadado:find (fluxo, CONVERSA) == "1" then
      return true
    end
  end
  return false
end

metadados:connect ("object-added", function (_, metadado)
  metadado:set (0, CONVERSA, "Spa:String", "1")
end)

SimpleEventHook {
  name = "hefesto/a-conversa-no-filtro-dela",
  after = { "linking/find-defined-target", "linking/find-filter-target", "linking/find-media-role-target",
            "linking/find-default-target", "linking/find-best-target" },
  before = "linking/prepare-link",
  interests = { EventInterest { Constraint { "event.type", "=", "select-target" } } },
  execute = function (event)
    local alvo = event:get_data ("target")
    local marca = alvo and tostring (alvo.properties["node.name"]):match ("^hefesto_mic_voz_(.+)$")
    local fluxo = tonumber (event:get_subject ().properties["node.id"])
    if not marca or not fluxo or not e_conversa (fluxo) then
      return
    end
    local itens = event:get_source ():call ("get-object-manager", "session-item")
    local dela = itens:lookup {
      type = "SiLinkable", Constraint { "node.name", "=", "hefesto_mic_conversa_" .. marca },
    }
    if dela then
      event:set_data ("target", dela)
    end
  end
}:register ()

SimpleEventHook {
  name = "hefesto/a-conversa-marcada-muda-de-filtro",
  interests = { EventInterest {
    Constraint { "event.type", "=", "metadata-changed" },
    Constraint { "metadata.name", "=", "default" },
    Constraint { "event.subject.key", "=", CONVERSA },
  } },
  execute = function (event)
    event:get_source ():call ("schedule-rescan", "linking")
  end
}:register ()

SimpleEventHook {
  name = "hefesto/mostrar-o-no-que-o-fluxo-usa",
  after = "linking/prepare-link",
  before = "linking/link-target",
  interests = { EventInterest { Constraint { "event.type", "=", "select-target" } } },
  execute = function (event)
    local alvo = event:get_data ("target")
    local fluxo = event:get_subject ():get_associated_proxy ("node")
    local no = alvo and alvo:get_associated_proxy ("node")
    local dono = fluxo and tonumber (fluxo.properties["client.id"])
    if not no or not dono then
      return
    end
    local tato = e_haptica (tostring (no.properties["node.name"] or ""))
        and fluxo.properties["media.class"] == "Stream/Output/Audio"
    usados[fluxo["bound-id"]] = { cliente = dono, no = no["bound-id"], tato = tato }
    if tato then
      acertar_todos ()
      return
    end
    for cliente in clientes:iterate () do
      if cliente["bound-id"] == dono then
        acertar (cliente, retrato ())
      end
    end
  end
}:register ()

local function so_por_escolha (nome)
  nome = tostring (nome or ""):lower ()
  return nome:find ("^hefesto[_-]") ~= nil or nome:find ("dualsense", 1, true) ~= nil
      or nome:find ("wireless[_ ]controller") ~= nil
end

SimpleEventHook {
  name = "hefesto/o-controle-so-e-padrao-por-escolha",
  before = { "default-nodes/find-selected-default-node", "default-nodes/find-stored-default-node",
             "default-nodes/find-best-default-node" },
  interests = { EventInterest { Constraint { "event.type", "=", "select-default-node" } } },
  execute = function (event)
    local vistos = event:get_data ("available-nodes")
    vistos = vistos and vistos:parse ()
    if not vistos or event:get_properties ()["default-node.type"] ~= "audio.sink" then
      return
    end
    local escolhido
    for metadado in metadados:iterate () do
      local dito = metadado:find (0, "default.configured.audio.sink")
      escolhido = dito and Json.Raw (dito):parse ().name
    end
    local ficam = {}
    for _, props in ipairs (vistos) do
      if props["node.name"] == escolhido or not so_por_escolha (props["node.name"]) then
        table.insert (ficam, Json.Object (props))
      end
    end
    if #ficam > 0 and #ficam < #vistos then
      event:set_data ("available-nodes", Json.Array (ficam))
    end
  end
}:register ()

nos:activate ()
clientes:activate ()
metadados:activate ()
fluxos:activate ()
