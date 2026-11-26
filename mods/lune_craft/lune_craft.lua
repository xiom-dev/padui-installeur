-- Crafting: the best material recipes for the stats you want.
--
-- The numbers are the craft window's own preview. For a plan and a material in every slot, each
-- stat is the mean of the chosen materials' stats over the plan's required quantities, clamped,
-- then "stretched" the way the game does (RM_FABER_STAT_TYPE::stretchItemStats in the shared game
-- code): the spread around the mean is widened, the energy lost to clamping is given back, and the
-- best stat gains +0.10 when every slot is filled. docs/crafting.md has the whole formula, which
-- tools/craft_calc.py implements in Python and tools/test_craft_calc.py checks against four crafts
-- made in game. This file is the same arithmetic in Lua, over the same numbers.
--
-- What it does not do: the plan's own stat factors and the per item base/max ranges are server
-- data that does not ship with the client, so a recipe's 0-100 figures are comparable with each
-- other and with the craft window, but they are not the finished item's numbers.
--
-- The data file (craft_data.lua, built by tools/make_craft_data.py) is optional: without it the
-- mod loads and says the data is missing. Material and item names come from the Sheet Index when it
-- is installed, else from craft_data_<lang>.lua, so they are in the player's language.

local mod = ModLoader:get("lune_craft")

-- Le texte pour une infobulle : le client lit comme du Latin-1 un texte Lua
-- pose dans .tooltip (accents en double caractere). Il passe donc par un
-- ucstring rempli depuis l'UTF-8 ; le texte brut en secours.
local function bulle(texte)
	local ok, u = pcall(function() local v = ucstring(); v:fromUtf8(texte); return v end)
	if ok and u then return u end
	return texte
end

Craft = Craft or {}
-- Cleared on every load so /luaReload retries after the data file has been generated.
Craft.tried, Craft.error = false, nil

---------------------------------------------------------------------------------------------------
-- The formula (rm_family.cpp constants)

local MIN_DELTA_WANTED = 0.3
local MAX_DELTA_FACTOR = 2.0
local BONUS_DELTA_THRESHOLD = 0.35
local BONUS_VALUE = 0.1
-- Backstop on the clamp redistribution loop: one pass per stat type.
local MAX_PASSES = 34

local function clamp01(v)
	if v < 0 then return 0 end
	if v > 1 then return 1 end
	return v
end

-- A stat as the craft window shows it, 0..100: the game drops the decimals rather than rounding
-- (60.9 shows as 60). The small epsilon keeps 0.6 * 100 = 59.999... from showing as 59.
function Craft.display(v)
	return math.floor(v * 100 + 1e-6)
end

-- stretchItemStats over the stats the item uses. values are 0..1, in stat order; returns a new
-- list. addBonus is false while any slot is still empty, as the craft window has it.
function Craft.stretch(values, addBonus)
	local n = #values
	local a = {}
	for i = 1, n do a[i] = clamp01(values[i]) end
	if n == 0 then return a end
	local energy, maxStat, best = 0, 0, 1
	for i = 1, n do
		energy = energy + a[i]
		if a[i] > maxStat then maxStat, best = a[i], i end
	end
	local mean = energy / n
	local maxDelta = maxStat - mean
	if maxDelta == 0 then return a end
	local bonus = (addBonus and maxDelta >= BONUS_DELTA_THRESHOLD) and BONUS_VALUE or 0
	if maxDelta < MIN_DELTA_WANTED then
		local factor = math.min(MIN_DELTA_WANTED / maxDelta, MAX_DELTA_FACTOR)
		local newEnergy, not0, not1 = 0, 0, 0
		for i = 1, n do
			a[i] = clamp01(mean + (a[i] - mean) * factor)
			newEnergy = newEnergy + a[i]
			if a[i] > 0 then not0 = not0 + 1 end
			if a[i] < 1 then not1 = not1 + 1 end
		end
		local delta = newEnergy - energy
		local passes = 0
		while math.abs(delta) > 0.001 * n and passes <= MAX_PASSES do
			local d = 0
			if delta > 0 then
				if not0 > 0 then d = -delta / not0 end
			elseif not1 > 0 then
				d = -delta / not1
			end
			newEnergy, not0, not1 = 0, 0, 0
			for i = 1, n do
				a[i] = clamp01(a[i] + d)
				newEnergy = newEnergy + a[i]
				if a[i] > 0 then not0 = not0 + 1 end
				if a[i] < 1 then not1 = not1 + 1 end
			end
			delta = newEnergy - energy
			passes = passes + 1
		end
	end
	if bonus > 0 then a[best] = clamp01(a[best] + bonus) end
	return a
end

---------------------------------------------------------------------------------------------------
-- The data

function Craft.load()
	if CraftData ~= nil then return true end
	if Craft.tried then return false end
	Craft.tried = true
	local ok, err = pcall(ModLoader.runFile, ModLoader, ModLoader.ROOT .. "lune_craft/craft_data.lua")
	if not ok then
		Craft.error = tostring(err)
		return false
	end
	return CraftData ~= nil
end

-- Stat indices a part uses, from its row of the relevance table. Cached: every search asks often.
local relCache = {}
local function relevantStats(part)
	local cached = relCache[part]
	if cached then return cached end
	local out = {}
	local row = CraftData.relevant[part] or ""
	for i = 1, #row do
		if string.sub(row, i, i) == "1" then out[#out + 1] = i end
	end
	relCache[part] = out
	return out
end

-- The stats one material contributes to one part, as { [statIndex] = 0..100 }, or nil when the
-- material cannot build that part.
local statCache = {}
function Craft.materialStats(sheet, part)
	local key = sheet .. "/" .. part
	local cached = statCache[key]
	if cached ~= nil then
		if cached == false then return nil end
		return cached
	end
	local mat = CraftData.mats[sheet]
	local entry = mat and mat.p and mat.p[part]
	if not entry then
		statCache[key] = false
		return nil
	end
	local vec = CraftData.vecs[entry[2]]
	local out = {}
	for i, stat in ipairs(relevantStats(part)) do out[stat] = vec[i] or 0 end
	statCache[key] = out
	return out
end

function Craft.materialOrigin(sheet, part)
	local mat = CraftData.mats[sheet]
	local entry = mat and mat.p and mat.p[part]
	return entry and entry[1] or nil
end

-- CItemSheet::canBuildItemPart: a material fits if its origin is COMMON, the item's, or the item
-- itself is COMMON.
function Craft.originOk(materialOrigin, itemOrigin)
	return materialOrigin == 1 or materialOrigin == itemOrigin or itemOrigin == 1
end

-- The stats an item uses: the union of its parts' relevant stats, in stat order. Also the divisor
-- per stat, which is the total required quantity of the parts that use it.
function Craft.itemStats(plan)
	local used, seen, counts = {}, {}, {}
	for _, pq in ipairs(plan.p) do
		for _, stat in ipairs(relevantStats(pq[1])) do
			if not seen[stat] then
				seen[stat] = true
				used[#used + 1] = stat
			end
			counts[stat] = (counts[stat] or 0) + pq[2]
		end
	end
	table.sort(used)
	return used, counts
end

-- The craft window preview for a plan and a choice of materials.
-- picks: { [part] = { { sheet, units }, ... } }. Returns the used stat indices and their 0..1
-- values, plus whether every slot was filled (counted per part, so overfilling one part does not
-- stand in for an empty one).
function Craft.predict(plan, picks)
	local used, counts = Craft.itemStats(plan)
	local sums, complete = {}, true
	for _, stat in ipairs(used) do sums[stat] = 0 end
	for _, pq in ipairs(plan.p) do
		local part, qty = pq[1], pq[2]
		local filled = 0
		for _, pick in ipairs(picks[part] or {}) do
			local stats = Craft.materialStats(pick[1], part)
			if stats then
				filled = filled + pick[2]
				for _, stat in ipairs(relevantStats(part)) do
					sums[stat] = sums[stat] + pick[2] * (stats[stat] or 0) / 100
				end
			end
		end
		if filled < qty then complete = false end
	end
	local means = {}
	for i, stat in ipairs(used) do
		means[i] = counts[stat] > 0 and clamp01(sums[stat] / counts[stat]) or 0
	end
	return used, Craft.stretch(means, complete), complete
end

---------------------------------------------------------------------------------------------------
-- Colour
--
-- Armour and jewellery get a colour from their materials (docs/crafting.md step 10, the client's
-- action_phrase_faber.cpp "setup Color" and the server's faber_action.cpp): every unit of material
-- in a slot adds 1 to that material's MpColor (0 red, 1 beige, 2 green, 3 turquoise, 4 blue,
-- 5 purple, 6 white, 7 black; only these count), the most units wins, a tie goes to the LOWEST
-- index, and no units at all is beige. The plan's fixed formula items are not materials and are not
-- counted. Weapons, ammo and tools get no colour: the data file marks the plans that do with k = 1.

local BEIGE = 1

function Craft.hasColour(plan)
	return plan ~= nil and plan.k == 1
end

-- counts: { [0..7] = units }. The first strictly greater count wins while scanning upward, which is
-- what sends a tie to the lower index.
function Craft.colourFromCounts(counts)
	local best, bestCount = BEIGE, 0
	for c = 0, 7 do
		local n = counts[c] or 0
		if n > bestCount then best, bestCount = c, n end
	end
	return best
end

-- A material's MpColor, or nil when the data has none (or one outside 0..7, which the game ignores).
function Craft.materialColour(sheet)
	local mat = CraftData.mats[sheet]
	local c = mat and mat.k
	if c ~= nil and c >= 0 and c <= 7 then return c end
	return nil
end

-- The colour of the item a plan builds from picks ({ [part] = { { sheet, units }, ... } }, as for
-- Craft.predict), or nil for a plan whose item gets no colour.
function Craft.itemColour(plan, picks)
	if not Craft.hasColour(plan) then return nil end
	local counts = {}
	for _, pq in ipairs(plan.p) do
		for _, pick in ipairs(picks[pq[1]] or {}) do
			local c = Craft.materialColour(pick[1])
			if c then counts[c] = (counts[c] or 0) + pick[2] end
		end
	end
	return Craft.colourFromCounts(counts)
end

---------------------------------------------------------------------------------------------------
-- The search
--
-- One candidate per distinct stat vector per part: materials of the same family and grade in
-- different ecosystems share a vector, and the data file interns them, so grouping by vector index
-- is free and the equivalents come out as alternatives on one line. For an item that gets a colour
-- the group is (vector, colour), since the same vector can come in different colours; each
-- candidate carries its colour.
--
-- Trying every combination is not affordable in game: with no filters the median plan has about
-- 400,000 of them and the worst nearly 600,000. So the field is cut down first, in the order
-- tools/craft_calc.py cuts it, and only then searched:
--   1. drop a candidate whose every wanted stat is matched or beaten by another candidate
--      (a Pareto prune: it can never be the better choice),
--   2. keep the best by weighted wanted contribution until the product fits MAX_COMBOS.
-- With a colour target (armour and jewellery) the same cuts apply with two changes: a candidate is only
-- dominated by one of its own colour, and the cut keeps the best candidate of every colour in each
-- part, so the target is never pruned out of reach.
-- Step 2 is not exact, because the stretch is not linear in the means, so the answer is "the best
-- found", not provably the best. render() says so when it has pruned.

local MAX_COMBOS = 12000
local MAX_PER_PART = 40

-- Candidates for one part, filtered the way the player asked.
-- filters: { grade = StatEnergy or nil, ecos = { letter = true } or nil, special = boolean,
--            byColour = boolean (split candidates by colour and record it on each) }
function Craft.candidates(part, qty, counts, used, itemOrigin, filters)
	local byVec = {}
	local order = {}
	for sheet, mat in pairs(CraftData.mats) do
		local entry = mat.p and mat.p[part]
		if entry then
			local keep = (mat.h == 1) or filters.special
			if keep and filters.grade and mat.e ~= filters.grade then keep = false end
			if keep and filters.ecos and not filters.ecos[mat.c or ""] then keep = false end
			if keep and not Craft.originOk(entry[1], itemOrigin) then keep = false end
			if keep then
				local colour = nil
				local groupKey = entry[2]
				if filters.byColour then
					colour = Craft.materialColour(sheet) or -1
					groupKey = entry[2] * 10 + colour + 1
				end
				local cand = byVec[groupKey]
				if cand then
					cand.keys[#cand.keys + 1] = sheet
				else
					-- The part's contribution to each used stat's mean, for this material in every slot.
					local stats = Craft.materialStats(sheet, part)
					local contribution = {}
					for i, stat in ipairs(used) do
						local value = stats[stat]
						contribution[i] = value and (qty * value / 100 / counts[stat]) or 0
					end
					cand = { keys = { sheet }, c = contribution, colour = colour }
					byVec[groupKey] = cand
					order[#order + 1] = cand
				end
			end
		end
	end
	for _, cand in ipairs(order) do table.sort(cand.keys) end
	return order
end

-- Drops candidates that another candidate matches or beats on every wanted stat.
-- sameColour: a candidate is only dominated by one of its own colour (a colour target needs that).
local function paretoPrune(cands, wantIndices, sameColour)
	if #cands < 3 or #wantIndices == 0 then return cands end
	local keep = {}
	for i, a in ipairs(cands) do
		local dominated = false
		for j, b in ipairs(cands) do
		if i ~= j and not dominated and (not sameColour or a.colour == b.colour) then
				local better, worse = false, false
				for _, w in ipairs(wantIndices) do
					if b.c[w] > a.c[w] then better = true elseif b.c[w] < a.c[w] then worse = true end
				end
				if better and not worse then dominated = true end
			end
		end
		if not dominated then keep[#keep + 1] = a end
	end
	return keep
end

-- The best `keep` of a slot's candidates by weighted wanted contribution. With a colour target also
-- the best candidate of every colour, which is how the target stays reachable.
local function cutSlot(slot, wantIndices, weights, keep, target)
	table.sort(slot.cands, function(a, b)
		local sa, sb = 0, 0
		for _, w in ipairs(wantIndices) do
			sa = sa + weights[w] * a.c[w]
			sb = sb + weights[w] * b.c[w]
		end
		return sa > sb
	end)
	local out, seen = {}, {}
	for i, cand in ipairs(slot.cands) do
		if i <= keep then
			out[#out + 1] = cand
			seen[cand.colour or false] = true
		end
	end
	if target ~= nil then
		for i = keep + 1, #slot.cands do
			local cand = slot.cands[i]
			if not seen[cand.colour or false] then
				seen[cand.colour or false] = true
				out[#out + 1] = cand
			end
		end
	end
	slot.cands = out
end

-- Searches a plan for the best recipes. want: { [statIndex] = weight }. Returns a list of
-- { score, min, mean, picks = { { part, qty, cand } }, values, colour }, best first, and whether
-- the field had to be pruned. filters.colour is a target colour (0..7), ignored for a plan whose
-- item gets none; when nothing reaches it the error is "no_colour".
-- Lune : maxCombos remplace MAX_COMBOS (la recherche approfondie va plus loin), et step, s'il
-- est donne, est appele a chaque combinaison : c'est lui qui rend la main au jeu.
function Craft.search(plan, want, balanced, filters, top, maxCombos, step)
	local limit = maxCombos or MAX_COMBOS
	local byColour = Craft.hasColour(plan)
	local target = byColour and filters.colour or nil
	if byColour then
		local copy = {}
		for k, v in pairs(filters) do copy[k] = v end
		copy.byColour = true
		filters = copy
	end
	local used, counts = Craft.itemStats(plan)
	local wantIndices, weights = {}, {}
	for i, stat in ipairs(used) do
		if want[stat] then
			wantIndices[#wantIndices + 1] = i
			weights[i] = want[stat]
		end
	end
	if #wantIndices == 0 then return nil, false, "no_wanted_stat" end

	local perPart, product = {}, 1
	for _, pq in ipairs(plan.p) do
		local cands = Craft.candidates(pq[1], pq[2], counts, used, plan.o, filters)
		if #cands == 0 then return nil, false, "no_material" end
		perPart[#perPart + 1] = { part = pq[1], qty = pq[2], cands = cands }
		product = product * #cands
	end

	local pruned = false
	if product > limit then
		pruned = true
		product = 1
		for _, slot in ipairs(perPart) do
			slot.cands = paretoPrune(slot.cands, wantIndices, target ~= nil)
			product = product * #slot.cands
		end
		-- Then the best by what the player asked for, from the largest list down, until it fits.
		local stuck = {}
		while product > limit do
			local biggest, size = nil, 0
			for _, slot in ipairs(perPart) do
				if not stuck[slot] and #slot.cands > size then biggest, size = slot, #slot.cands end
			end
			if not biggest or size <= 1 then break end
			cutSlot(biggest, wantIndices, weights, math.max(1, math.min(MAX_PER_PART, math.floor(size * 0.6))), target)
			if #biggest.cands >= size then stuck[biggest] = true end   -- only the colours' best are left
			product = 1
			for _, slot in ipairs(perPart) do product = product * #slot.cands end
		end
	end

	-- Walk the product with an odometer rather than recursion, scoring each combination.
	local slots = #perPart
	local pick, results = {}, {}
	for i = 1, slots do pick[i] = 1 end
	local means = {}
	local colourCounts = {}
	while true do
		if step then step() end
		local colour = nil
		if byColour then
			for c = 0, 7 do colourCounts[c] = 0 end
			for s = 1, slots do
				local c = perPart[s].cands[pick[s]].colour
				if c and c >= 0 then colourCounts[c] = colourCounts[c] + perPart[s].qty end
			end
			colour = Craft.colourFromCounts(colourCounts)
		end
		-- A combination of another colour than the target is not a result; the odometer still turns.
		if target == nil or colour == target then
			for i = 1, #used do means[i] = 0 end
			for s = 1, slots do
				local contribution = perPart[s].cands[pick[s]].c
				for i = 1, #used do means[i] = means[i] + contribution[i] end
			end
			for i = 1, #used do if means[i] > 1 then means[i] = 1 end end
			local values = Craft.stretch(means, true)
			local total, lowest = 0, 1
			for _, w in ipairs(wantIndices) do
				total = total + weights[w] * values[w]
				if values[w] < lowest then lowest = values[w] end
			end
			local score = balanced and (lowest * 1000 + total) or (total * 1000 + lowest)
			-- Keep only the leaders: a short insertion sorted list, no heap needed for a handful.
			if #results < top or score > results[#results].score then
				local entry = { score = score, min = lowest, mean = total / #wantIndices, values = values, pick = {},
					colour = colour }
				for s = 1, slots do entry.pick[s] = pick[s] end
				local at = #results + 1
				for i = 1, #results do
					if score > results[i].score then at = i break end
				end
				table.insert(results, at, entry)
				if #results > top then table.remove(results) end
			end
		end
		-- Odometer: advance the last slot, carrying.
		local s = slots
		while s >= 1 do
			pick[s] = pick[s] + 1
			if pick[s] <= #perPart[s].cands then break end
			pick[s] = 1
			s = s - 1
		end
		if s < 1 then break end
	end

	if target ~= nil and #results == 0 then return nil, pruned, "no_colour", used end
	for _, entry in ipairs(results) do
		entry.picks = {}
		for s = 1, slots do
			entry.picks[s] = { part = perPart[s].part, qty = perPart[s].qty, cand = perPart[s].cands[entry.pick[s]] }
		end
	end
	return results, pruned, nil, used
end

---------------------------------------------------------------------------------------------------
-- Lune : la recherche approfondie
--
-- Craft.search ne met qu'un materiau par partie et s'arrete a MAX_COMBOS combinaisons, pour
-- repondre tout de suite. Ses meilleures recettes servent ensuite de point de depart a une
-- recherche plus longue, etalee sur les tics du serveur pour ne pas figer le jeu :
--   - une partie peut melanger deux materiaux (3 unites de l'un, 2 de l'autre) ;
--   - chaque recette est amelioree partie par partie, tant que son score monte, en essayant pour
--     chaque partie tous les materiaux qui restent apres le tri de Pareto, et les melanges.
-- Un melange donne a la partie la moyenne ponderee de ses deux materiaux : c'est ce que fait
-- Craft.predict, qui accepte deja plusieurs materiaux par partie.

local MAX_MATS = 6       -- materiaux par recette au plus : la place dans l'apercu et les epingles
local MIX_BASE = 12      -- par partie, les materiaux qu'on essaie de melanger deux a deux
local DEEP_SEEDS = 20    -- recettes de depart, de chacune des deux recherches
local DEEP_SWEEPS = 6    -- tours d'amelioration au plus par recette de depart
local DEEP_COMBOS = 500000   -- la recherche un materiau par partie, en grand (quelques secondes)
-- Une tranche de calcul par tic (environ 10 tics par seconde) : 15 ms mesurees a l'horloge du
-- jeu, ou, sans horloge, un nombre fixe d'essais.
local DEEP_SLICE_MS = 15
local DEEP_SLICE_COUNT = 3000

-- Ce que la recherche appelle a chaque essai : rend la main au jeu quand la tranche est finie.
local function sliceStep()
	local n, start = 0, nil
	return function()
		n = n + 1
		if n % 64 ~= 0 then return end
		if nltime and nltime.getLocalTime then
			local ok, now = pcall(nltime.getLocalTime)
			if ok and type(now) == "number" then
				start = start or now
				if now - start >= DEEP_SLICE_MS then
					coroutine.yield()
					start = nil
				end
				return
			end
		end
		if n >= DEEP_SLICE_COUNT then
			n = 0
			coroutine.yield()
		end
	end
end

-- Le score d'une recette, comme Craft.search le calcule. means est modifie (plafonne a 1).
local function scoreOf(means, wantIndices, weights, balanced)
	for i = 1, #means do if means[i] > 1 then means[i] = 1 end end
	local values = Craft.stretch(means, true)
	local total, lowest = 0, 1
	for _, w in ipairs(wantIndices) do
		total = total + weights[w] * values[w]
		if values[w] < lowest then lowest = values[w] end
	end
	local score = balanced and (lowest * 1000 + total) or (total * 1000 + lowest)
	return score, values, total, lowest
end

-- Ce qui distingue un candidat d'un autre dans une partie.
local function candKey(cand)
	if cand.mix then
		return cand.mix[1].key .. "*" .. cand.mix[1].units .. "+" .. cand.mix[2].key .. "*" .. cand.mix[2].units
	end
	return table.concat(cand.keys, ",") .. "/" .. tostring(cand.colour)
end

-- Les materiaux d'une partie d'une recette : { { keys, units }, ... }, le plus gros d'abord.
function Craft.pickMats(pick)
	if pick.cand.mix then
		return { { keys = pick.cand.mix[1].keys, units = pick.cand.mix[1].units },
			{ keys = pick.cand.mix[2].keys, units = pick.cand.mix[2].units } }
	end
	return { { keys = pick.cand.keys, units = pick.qty } }
end

-- Le texte des quantites sous l'icone d'une partie : "5x", ou "3+2" pour un melange.
function Craft.pickQty(pick)
	if pick.cand.mix then
		return string.format("%d+%d", pick.cand.mix[1].units, pick.cand.mix[2].units)
	end
	return string.format("%dx", pick.qty)
end

-- Les melanges d'une partie : pour deux candidats a et b de la meme couleur, k unites de a et
-- qty - k de b. On ne melange que les meilleurs par score pondere, et le meilleur sur chaque
-- caracteristique voulue : ce sont les extremes qui, melanges, comblent un manque.
local function mixCandidates(slot, wantIndices, weights)
	local q = slot.qty
	if q < 2 or #slot.cands < 2 then return {} end
	local sorted = {}
	for i, cand in ipairs(slot.cands) do sorted[i] = cand end
	local function weighted(cand)
		local s = 0
		for _, w in ipairs(wantIndices) do s = s + weights[w] * cand.c[w] end
		return s
	end
	table.sort(sorted, function(a, b) return weighted(a) > weighted(b) end)
	local base, seen = {}, {}
	local function take(cand)
		if cand and not seen[cand] then seen[cand] = true; base[#base + 1] = cand end
	end
	for i = 1, math.min(MIX_BASE, #sorted) do take(sorted[i]) end
	for _, w in ipairs(wantIndices) do
		local best = nil
		for _, cand in ipairs(slot.cands) do
			if best == nil or cand.c[w] > best.c[w] then best = cand end
		end
		take(best)
	end
	local mixes = {}
	for i = 1, #base do
		for j = i + 1, #base do
			local a, b = base[i], base[j]
			if a.colour == b.colour then
				for k = 1, q - 1 do
					local big, small, kb = a, b, k
					if q - k > k then big, small, kb = b, a, q - k end
					local c = {}
					for n = 1, #a.c do c[n] = (k * a.c[n] + (q - k) * b.c[n]) / q end
					local cand = { keys = big.keys, c = c, colour = a.colour, mix = {
						{ keys = big.keys, key = candKey(big), units = kb },
						{ keys = small.keys, key = candKey(small), units = q - kb } } }
					cand.key = candKey(cand)
					mixes[#mixes + 1] = cand
				end
			end
		end
	end
	return mixes
end

-- Le travail de la recherche approfondie, a faire tourner dans une coroutine : elle rend la main
-- (coroutine.yield) tous les DEEP_BUDGET essais. job.progress va de 0 a 1 ; a la fin, job.results
-- est la liste des meilleures recettes (meme forme que Craft.search) et job.better le nombre de
-- recettes qui n'existaient pas dans la premiere liste.
function Craft.deepWork(job)
	local plan, want, balanced, filters, top = job.plan, job.want, job.balanced, job.filters, job.top
	local step = sliceStep()
	-- D'abord la recherche un materiau par partie, sans la couper a MAX_COMBOS : ses meilleures
	-- recettes rejoignent celles de la premiere liste comme points de depart.
	job.phase = "wide"
	local wide = Craft.search(plan, want, balanced, filters, top, DEEP_COMBOS, step)
	job.phase = "mix"
	local starts, taken = {}, {}
	for _, list in ipairs({ job.seeds, wide or {} }) do
		for n, entry in ipairs(list) do
			local sig = Craft.entrySig(entry)
			if n <= DEEP_SEEDS and not taken[sig] then
				taken[sig] = true
				starts[#starts + 1] = entry
			end
		end
	end
	local byColour = Craft.hasColour(plan)
	local target = byColour and filters.colour or nil
	if byColour then
		local copy = {}
		for k, v in pairs(filters) do copy[k] = v end
		copy.byColour = true
		filters = copy
	end
	local used, counts = Craft.itemStats(plan)
	local wantIndices, weights = {}, {}
	for i, stat in ipairs(used) do
		if want[stat] then
			wantIndices[#wantIndices + 1] = i
			weights[i] = want[stat]
		end
	end
	local slots = {}
	for s, pq in ipairs(plan.p) do
		local cands = paretoPrune(Craft.candidates(pq[1], pq[2], counts, used, plan.o, filters), wantIndices,
			target ~= nil)
		slots[s] = { part = pq[1], qty = pq[2], cands = cands, byKey = {} }
		for _, cand in ipairs(cands) do
			cand.key = candKey(cand)
			slots[s].byKey[cand.key] = cand
		end
	end
	-- Le tri de Pareto ne tient pas compte des melanges : un materiau domine peut encore servir a
	-- un melange, mais ce sont les meilleurs qu'on melange (mixCandidates).
	for _, slot in ipairs(slots) do
		local mixes = mixCandidates(slot, wantIndices, weights)
		for _, cand in ipairs(mixes) do slot.cands[#slot.cands + 1] = cand end
	end
	local nSlots = #slots
	local maxMixes = math.max(0, MAX_MATS - nSlots)

	-- Les recettes de depart : celles de Craft.search, retrouvees dans les listes ci-dessus.
	local seeds = {}
	for _, entry in ipairs(starts) do
		local picked = {}
		for s, pick in ipairs(entry.picks) do
			local key = candKey(pick.cand)
			local cand = slots[s].byKey[key]
			if cand == nil then
				-- Domine apres le tri : il reste un point de depart valable.
				cand = { keys = pick.cand.keys, c = pick.cand.c, colour = pick.cand.colour, key = key }
				slots[s].byKey[key] = cand
				slots[s].cands[#slots[s].cands + 1] = cand
			end
			picked[s] = cand
		end
		seeds[#seeds + 1] = picked
	end

	local colourCounts = {}
	local function colourOf(picked)
		if not byColour then return nil end
		for c = 0, 7 do colourCounts[c] = 0 end
		for s = 1, nSlots do
			local c = picked[s].colour
			if c and c >= 0 then colourCounts[c] = colourCounts[c] + slots[s].qty end
		end
		return Craft.colourFromCounts(colourCounts)
	end

	local nUsed = #used
	local means, sums = {}, {}
	local function evaluate(picked)
		for i = 1, nUsed do means[i] = 0 end
		for s = 1, nSlots do
			local c = picked[s].c
			for i = 1, nUsed do means[i] = means[i] + c[i] end
		end
		return scoreOf(means, wantIndices, weights, balanced)
	end

	local found = {}
	local function signature(picked)
		local parts = {}
		for s = 1, nSlots do parts[s] = picked[s].key end
		return table.concat(parts, "|")
	end
	local function record(picked)
		local sig = signature(picked)
		if found[sig] then return end
		local colour = colourOf(picked)
		if target ~= nil and colour ~= target then return end
		local score, values, total, lowest = evaluate(picked)
		local entry = { score = score, min = lowest, mean = total / #wantIndices, values = values,
			colour = colour, picks = {}, sig = sig }
		for s = 1, nSlots do
			entry.picks[s] = { part = slots[s].part, qty = slots[s].qty, cand = picked[s] }
		end
		found[sig] = entry
	end

	for n, seed in ipairs(seeds) do
		local picked = {}
		for s = 1, nSlots do picked[s] = seed[s] end
		local best = evaluate(picked)
		local mixed = 0
		for s = 1, nSlots do if picked[s].mix then mixed = mixed + 1 end end
		for _ = 1, DEEP_SWEEPS do
			local improved = false
			for s = 1, nSlots do
				-- La somme des autres parties, une fois pour toute la partie s.
				for i = 1, nUsed do sums[i] = 0 end
				for o = 1, nSlots do
					if o ~= s then
						local c = picked[o].c
						for i = 1, nUsed do sums[i] = sums[i] + c[i] end
					end
				end
				local current = picked[s]
				local otherMixes = mixed - (current.mix and 1 or 0)
				local bestCand = current
				for _, cand in ipairs(slots[s].cands) do
					if cand ~= current and (not cand.mix or otherMixes < maxMixes) then
						local ok = true
						if target ~= nil and cand.colour ~= current.colour then
							picked[s] = cand
							ok = colourOf(picked) == target
							picked[s] = current
						end
						if ok then
							for i = 1, nUsed do means[i] = sums[i] + cand.c[i] end
							local score = scoreOf(means, wantIndices, weights, balanced)
							if score > best + 1e-9 then best, bestCand = score, cand end
							step()
						end
					end
				end
				if bestCand ~= current then
					picked[s] = bestCand
					mixed = otherMixes + (bestCand.mix and 1 or 0)
					improved = true
				end
			end
			if not improved then break end
		end
		record(seed)
		record(picked)
		job.progress = n / #seeds
	end

	-- Les meilleures, sans doublon, au format de Craft.search.
	local list = {}
	for _, entry in pairs(found) do list[#list + 1] = entry end
	table.sort(list, function(a, b) return a.score > b.score end)
	local results = {}
	for i = 1, math.min(top, #list) do results[i] = list[i] end
	local before = {}
	for _, entry in ipairs(job.seeds) do
		local parts = {}
		for s, pick in ipairs(entry.picks) do parts[s] = candKey(pick.cand) end
		before[table.concat(parts, "|")] = true
	end
	local better = 0
	for _, entry in ipairs(results) do
		if not before[entry.sig] then better = better + 1 end
	end
	job.results, job.better, job.progress = results, better, 1
end

-- La signature d'une recette de la liste, pour retrouver celle qu'on regardait.
function Craft.entrySig(entry)
	if entry.sig then return entry.sig end
	local parts = {}
	for s, pick in ipairs(entry.picks) do parts[s] = candKey(pick.cand) end
	return table.concat(parts, "|")
end

---------------------------------------------------------------------------------------------------
-- Names

-- The mod's own names and descriptions, in the player's language. The Sheet Index has the names
-- too and is preferred when it is installed, since it covers everything rather than just what this
-- window shows; these are what let the mod work without it.
local function loadNames()
	if Craft.namesTried then return end
	Craft.namesTried = true
	pcall(mod.runLangFile, mod, "craft_data_%s.lua")
	Craft.names, Craft.desc = CraftNames or {}, CraftDesc or {}
end

local function stripExtension(sheet)
	return string.match(sheet or "", "^(.-)%.%a+$") or sheet or ""
end

-- The inventories the material checklist will count. Each lists the database paths it might live
-- under: the server-replicated branch and, where the client keeps its own display copy, the LOCAL
-- one. The bag is in SERVER; the open mektoub bag turned out to be in LOCAL, not SERVER, so the
-- checklist has to read whichever branch the client actually filled - which /craft debug inv probes
-- by scanning both. The seven animal slots (mounts and packers, up to three of them) are each a
-- separate branch whose index is glued to the name - PACK_ANIMAL0, not PACK_ANIMAL:0, which is how
-- the client's own bag window binds them (%set_base:PACK_ANIMAL<n>, set_base = LOCAL:INVENTORY). The
-- guild hall has no LOCAL copy. Only what the client has synced carries anything: the field has the
-- bag and an open animal bag, the apartment and guild hall only when the player is at them.
local INVENTORIES = {
	{ id = "bag", bases = { "SERVER:INVENTORY:BAG", "LOCAL:INVENTORY:BAG" }, slots = 500 },
	{ id = "pack", bases = { "SERVER:INVENTORY:PACK_ANIMAL", "LOCAL:INVENTORY:PACK_ANIMAL" },
		slots = 500, animals = 7 },
	{ id = "room", bases = { "SERVER:INVENTORY:ROOM", "LOCAL:INVENTORY:ROOM" }, slots = 1000 },
	{ id = "guild", bases = { "SERVER:GUILD:INVENTORY" }, slots = 10000 },
}

-- Walks one inventory path, calling see(sheetId, quantity) for every slot that holds something.
-- Reading a SERVER: path is allowed; only writing one is not (docs/client_notes.md).
local function scanSlots(base, slots, see)
	for i = 0, slots - 1 do
		local sheet = getDbProp(base .. ":" .. i .. ":SHEET")
		if sheet ~= 0 then see(sheet, getDbProp(base .. ":" .. i .. ":QUANTITY")) end
	end
end

-- The branch of one animal slot: the index is part of the name (PACK_ANIMAL0), then the slots hang
-- off it with a colon as everywhere else.
local function animalBase(base, a)
	return base .. a
end

-- Reads the inventories in steps, so a scan can be spread over many ticks. A job is walked slot by
-- slot in a fixed order (inventory, base, animal, slot), and stepJob stops when its budget of
-- getDbProp calls is spent and carries on from the same place next time. Each inventory is read on
-- its own and inside pcall: the apartment and guild hall paths are assumed (untested, the player has
-- neither), so if one is wrong, or the client hands back a value in a shape this does not expect, that
-- inventory is dropped and the pass reports reached = false rather than breaking the count. A missing
-- leaf reads as 0, so a wrong path contributes nothing - it cannot miscount upward. The first base that
-- holds anything wins: the bag and animals read the same from SERVER and LOCAL, so once one has
-- answered there is no need to add the other and double-count. An inventory's counts go into a
-- scratch table that is merged only when the whole inventory read, so a failure half way adds nothing.
local function newJob()
	return { i = 1, b = 1, a = 0, s = 0, mine = {}, names = {}, filled = 0, counts = {}, reached = true }
end

local function nextInventory(job)
	job.i, job.b, job.a, job.s = job.i + 1, 1, 0, 0
	job.mine, job.filled = {}, 0
end

local function noteSlot(job, sheet, qty)
	local key = job.names[sheet]
	if key == nil then
		key = stripExtension(type(sheet) == "number" and getSheetName and getSheetName(sheet) or sheet)
		job.names[sheet] = key
	end
	job.mine[key] = (job.mine[key] or 0) + (tonumber(qty) or 0)
	job.filled = job.filled + 1
end

-- Spends up to `budget` getDbProp calls (never more: a slot is read two at a time or not at all).
-- Returns true once every inventory has been read; job.counts and job.reached are then final.
local function stepJob(job, budget)
	while budget >= 2 do
		local inv = INVENTORIES[job.i]
		if inv == nil then return true end
		local base = inv.bases[job.b]
		local ok = pcall(function()
			local path = inv.animals and (base .. job.a) or base
			while job.s < inv.slots and budget >= 2 do
				local sheet = getDbProp(path .. ":" .. job.s .. ":SHEET")
				budget = budget - 1
				if sheet ~= 0 then
					noteSlot(job, sheet, getDbProp(path .. ":" .. job.s .. ":QUANTITY"))
					budget = budget - 1
				end
				job.s = job.s + 1
			end
		end)
		if not ok then
			job.reached = false
			nextInventory(job)
		elseif job.s >= inv.slots then
			job.s = 0
			if inv.animals and job.a + 1 < inv.animals then
				job.a = job.a + 1
			elseif job.filled > 0 or job.b >= #inv.bases then
				for key, n in pairs(job.mine) do job.counts[key] = (job.counts[key] or 0) + n end
				nextInventory(job)
			else
				job.b, job.a = job.b + 1, 0
			end
		end
	end
	return INVENTORIES[job.i] == nil
end

-- Everything the client currently holds, in one go: { counts = { [sheet key] = units }, reached }.
-- reached is false when an inventory's scan failed, so a zero can be shown as "not sure" rather
-- than a false "need to gather". One pass serves every slot of every pin. This is synchronous (some
-- 20,000 reads with nothing in the bag or mounts), so the pinned window only uses it when it has no
-- snapshot at all, and refreshes with the budgeted version below.
function Craft.inventorySnapshot()
	Craft.snapshots = (Craft.snapshots or 0) + 1
	local job = newJob()
	stepJob(job, math.huge)
	return { counts = job.counts, reached = job.reached }
end

-- How many units of a recipe slot's accepted materials the player is carrying, and whether every
-- inventory could be read. wanted is the slot's set of accepted sheet keys (the search returns
-- equivalents); the count is summed across the bag, the animals, the apartment and the guild hall.
-- snapshot is optional: pass one from Craft.inventorySnapshot() to count many slots from one scan.
function Craft.haveUnits(wanted, snapshot)
	snapshot = snapshot or Craft.inventorySnapshot()
	local total = 0
	for key in pairs(wanted) do total = total + (snapshot.counts[key] or 0) end
	return total, snapshot.reached
end

-- A material's or item's name in the player's language: the Sheet Index first, then the mod's own
-- table, and failing both the sheet name, which is at least recognisable.
function Craft.name(sheet)
	if SheetDB and SheetDB.name then
		local name = SheetDB.name(sheet)
		if name then return name end
	end
	loadNames()
	return Craft.names[stripExtension(sheet)] or sheet
end

-- "MPMF Magic focus" -> "Magic focus": the sheet key's prefix is not for showing.
function Craft.partName(part)
	local name = CraftData.parts[part] or tostring(part)
	return string.match(name, "^%S+%s+(.+)$") or name
end

function Craft.statName(stat)
	local name = CraftData.stats[stat] or tostring(stat)
	-- "ElementalCastingTimeFactor" -> "Elemental Casting Time"; the game shows these as phrases and
	-- the window has no room for the Factor suffix. Used only as the fallback below.
	name = string.gsub(name, "Factor$", "")
	name = string.gsub(name, "(%l)(%u)", "%1 %2")
	-- The game has its own name for every one of these, in the player's language, and its craft
	-- window uses them: mpstat0..mpstat33, in the same order as the sheet's stats. They are not
	-- always a translation of the internal name - stat 2 is "Weight" in the sheet and "Lightness"
	-- in game, stat 13 is "Blunt" and "Smashing" - so the game's wording wins where it exists.
	return ModLoader:gameText("mpstat" .. (stat - 1), name)
end

-- Plans whose sheet, built item or item name contains the text, best match first.
function Craft.findPlans(text)
	if not Craft.load() then return {} end
	local needle = string.lower(text or "")
	local out = {}
	for sheet, plan in pairs(CraftData.plans) do
		local name = Craft.name(plan.i)
		if needle == "" or string.find(string.lower(sheet), needle, 1, true)
			or string.find(string.lower(plan.i), needle, 1, true)
			or string.find(string.lower(name), needle, 1, true) then
			out[#out + 1] = { sheet = sheet, plan = plan, name = name }
		end
	end
	table.sort(out, function(a, b)
		if a.name == b.name then return a.sheet < b.sheet end
		return ModLoader.sortKey(a.name) < ModLoader.sortKey(b.name)
	end)
	return out
end

-- The second line under a crafted item's name ("High Quality Fyros Heavy Vest"). The client fills
-- that column in for English and German and barely at all for French, so a language without one
-- falls back to the English file rather than showing nothing.
function Craft.description(sheet)
	loadNames()
	local base = stripExtension(sheet)
	local own = Craft.desc[base]
	if own then return own end
	if not Craft.descEnTried then
		Craft.descEnTried = true
		if ModLoader.lang ~= "en" then
			CraftDesc = nil
			pcall(ModLoader.runFile, ModLoader, ModLoader.ROOT .. "lune_craft/craft_data_en.lua")
			Craft.descEn = CraftDesc or {}
		else
			Craft.descEn = Craft.desc
		end
	end
	return (Craft.descEn and Craft.descEn[base]) or ""
end

function Craft.status()
	if not Craft.load() then return mod:t("no_data") end
	local mats, plans = 0, 0
	for _ in pairs(CraftData.mats) do mats = mats + 1 end
	for _ in pairs(CraftData.plans) do plans = plans + 1 end
	return mod:t("counts", mats, plans, tostring(CraftData.generated))
end

---------------------------------------------------------------------------------------------------
-- The window
--
-- Built in the style of Identity -> Stats (docs/ui_style.md): uppercase titles, a dark inset per
-- section framed the way inner_thin_border frames the game's panels, and the controls as direct
-- children of content so find() reaches them.
--
-- The plan and the filters are chosen from selectors: arrows to step one at a time, and the value
-- between them opens the whole list as a menu. There are 974 plans, so one flat list is useless:
-- the craft tool, the kind of item and the race narrow it first, and only the plans that survive
-- all three are listed.
--
-- The game's own combo_box was tried here first and is deliberately not used: it never filled (no
-- mod in this repo had used one, and it needs more than its documented children), and a group
-- bound to a database leaf with value= registers an interface link - with those six in the window
-- the client segfaulted in CInterfaceLink::updateAllLinks() at login. Nothing here binds a link
-- now; the only database leaves left are the item slots' :SHEET, which the Harvest Tracker has
-- used all along.
-- "Only offer what is there" from the style guide, applied to the drop downs themselves: an origin
-- that no plan in the chosen category uses is not offered.
--
-- /craft <text> still works and now acts as a filter over the plan list as well.

local WIN_W, WIN_H = 420, 616
local PAD = 8
local LABEL_COLOR = "255 255 255 192"
local TITLE_COLOR = "255 255 255 255"
local VALUE_COLOR = "255 200 80 255"
local SMALL_COLOR = "150 150 150 255"
local DB = "UI:TEMP:CRAFT:"

-- An item uses at most 17 of the 34 stats (measured over all 974 plans), so 18 slots in two
-- columns always hold them; render() packs the ones this item uses and hides the rest.
local STAT_SLOTS = 18
local STAT_COLS = 2
local STAT_PITCH = 18
-- Five results, each one line: its numbers, then an item slot per part (4 at most) with the
-- quantity beside it. One line rather than a numbers line above a row of slots, because five of
-- those did not fit the window and the window cannot scroll.
local RESULTS = 4              -- rows on screen; the search keeps TOP_RESULTS and pages through them
local TOP_RESULTS = 20
local PART_SLOTS = 4
-- Lune : un melange met deux materiaux dans une partie. L'apercu et les epingles montrent chaque
-- materiau ; une ligne de resultat garde une case par partie (le materiau principal, "3+2").
local MAT_SLOTS = 6
local PREVIEW_PITCH = 56
local PIN_PITCH = 48
-- A sheet control draws at the client's own item size whatever width is asked for (78 of the 80 in
-- the client's XML give none), so the rows are built around 40.
local SLOT, SLOT_PITCH = 40, 64
local RESULT_PITCH = 40   -- an item slot is 40, so the rows sit flush
local RESULT_HEAD_W = 104         -- room for "#1  86 / 86" before the first slot
local COMBO_H = 20

-- The preview window: the stats a chosen recipe would give, drawn as the game's own gauge, the way
-- the craft window previews an item. One row per stat the item uses, so it is sized for the 18 the
-- main window allows for.
-- Wide enough for the longest value text, "100/100" (a stat is clamped to 100), at 8 pixels a
-- character (pessimistic for fontsize 10), ending PAD short of the edge like the names start PAD in.
local PREVIEW_W = 376   -- Lune : 360 avant, six materiaux maintenant
local PREVIEW_ROW = 18
local PREVIEW_ITEM = 40          -- the item's own icon, as the game draws it
local PREVIEW_MATS = 56          -- the dark box holding the recipe's materials
local PREVIEW_TOP = 6 + PREVIEW_ITEM + 10 + PREVIEW_MATS + 12
local PREVIEW_H = PREVIEW_TOP + STAT_SLOTS * PREVIEW_ROW + 14   -- padding under the last bar
local BAR_W, BAR_H = 104, 8
local BAR_X = 170

-- The pinned recipes window: each pin is a section of its own (the dark inset the other windows use),
-- five to a page. A section is the plan's name across the top with the unpin button at its right end;
-- under that the item's icon centred in the head column beside a slot per material with have/need
-- under it. Tabs (the craft categories) sit on top, a type drop down under them. Five sections of
-- 86 with a gap of 3 and the pager row make a window 581 high, under the main window's 616.
local PIN_ROWS = 5
local PIN_W = WIN_W
local PIN_SECT_H = 86                       -- name row 28, the 40 pixel slots, the count line, padding
local PIN_GAP = 3                           -- between sections
local PIN_ROW_H = PIN_SECT_H + PIN_GAP
local PIN_TABS_Y = -4
local PIN_SEL_Y = -34
local PIN_BOX_Y = -60                       -- the top of the first section
local PIN_BOX_H = PIN_ROWS * PIN_ROW_H - PIN_GAP
local PIN_PAGER_Y = -(-PIN_BOX_Y + PIN_BOX_H + 4)
-- The pager row (a 24 pixel button), 10 pixels of padding under it, the header strip, and the 25 the
-- Harvest Tracker's window came back short by in game (the frame eats more than the arithmetic says).
-- Pinned as min = max height, so the padding cannot be resized away.
local PIN_H = -PIN_PAGER_Y + 24 + 10 + 16 + 25
local PIN_NAME_MAX = 44                     -- characters of name that fit beside the unpin button
local BOX_PIECES = { "bg", "tl", "tr", "br", "bl", "t", "b", "l", "r" }
local PIN_MAX_PER_KIND = 20                 -- pins per (category, kind)
local PIN_REFRESH_TICKS = 10                -- the server tick is about 10 a second: a new pass starts a second after the last
local PIN_READ_BUDGET = 1500                -- getDbProp calls a tick may spend on a pass: the 20,000 take ~14 ticks
local MET_COLOR = "120 255 120 255"

-- Section geometry, kept here so the four of them can be checked against WIN_H in one place: each
-- entry is the title's y and the height of its box, which starts 16 below the title. The last
-- thing drawn is the note under the results box, and it has to land above -WIN_H; the test in
-- tools/test_harness.py checks that arithmetic rather than trusting it.
-- Everything here is positioned inside content, which the client places under the window's 16px
-- header strip: a y of -574 is drawn 590 down the window, not 574. HEADER is that debt, repaid out
-- of the section heights so the last row still lands inside the window.
local HEADER = 16
local PLAN_Y, PLAN_H = -4, 52           -- two rows of selectors
local STATS_Y, STATS_H = -78, STAT_SLOTS / STAT_COLS * STAT_PITCH + 12
local OPTIONS_Y, OPTIONS_H = -274, 62   -- the two lists, the objective row, and padding under it
local RESULTS_Y, RESULTS_H = -358, 30 + RESULTS * RESULT_PITCH + 8   -- a heading row, then the recipes
local PAGER_Y = RESULTS_Y - 16 - RESULTS_H - 4   -- the last row drawn, and it has to clear -WIN_H
local NOTE_Y = PAGER_Y

-- The selectors, in the order they are drawn.
local SELECTORS = {
	{ id = "cat", x = PAD + 6, w = 108, row = "plan", line = 1 },
	{ id = "kind", x = PAD + 118, w = 140, row = "plan", line = 1 },
	{ id = "org", x = PAD + 262, w = 92, row = "plan", line = 1 },
	{ id = "plan", x = PAD + 6, w = 376, row = "plan", line = 2 },
	-- Three to a row, inside the same right edge as the plan selector above: at 124 wide the last
	-- one hung over the window frame.
	{ id = "grade", x = PAD + 6, w = 121, row = "options", line = 1 },
	{ id = "eco", x = PAD + 133, w = 121, row = "options", line = 1 },
	{ id = "colour", x = PAD + 260, w = 121, row = "options", line = 1 },
}

-- Tool types, read off the decoded plans: 0 armour, 1 jewellery, 2 ammo, 3 ranged, 4 melee. The
-- data stores the raw number, so the list is indexed by it plus one.
local CATEGORIES = { "armour", "jewellery", "ammo", "ranged", "melee" }
-- The client's own icon for each item part, in FABER_TYPES order. The craft window draws these
-- beside its slots; the names come from the atlas listing in interfaces.bnp (ico_gripp really does
-- have two p's). The tool parts at the end have no icon of their own, so they borrow the toolbox.
local PART_ICONS = {
	"ico_blade.tga", "ico_hammer.tga", "ico_pointe.tga", "ico_shaft.tga", "ico_gripp.tga",
	"ico_counterweight.tga", "ico_trigger.tga", "ico_firing_pin.tga", "ico_barrel.tga",
	"ico_explosif.tga", "ico_ammo_jacket.tga", "ico_ammo_bullet.tga", "ico_armor_shell.tga",
	"ico_lining.tga", "ico_stuffing.tga", "ico_armor_clip.tga", "ico_jewel_stone_support.tga",
	"ico_jewel_stone.tga", "ico_toolbox.tga", "ico_toolbox.tga", "ico_toolbox.tga",
	"ico_foreuse.tga", "ico_hammer.tga", "ico_fire.tga", "ico_clothes.tga", "ico_magic_focus.tga",
}
local PART_ICON_SIZE = 20

local GRADES = { 0, 20, 35, 50, 65, 80 }          -- Any, then StatEnergy per grade
local ECOS = { "", "c", "d", "f", "j", "l", "p" } -- Any, common, desert, forest, jungle, lakes, roots
local COLOUR_OPTIONS = { -1, 0, 1, 2, 3, 4, 5, 6, 7 } -- Any, then the MpColor indices
-- The game's own armour_color_0..7 defines (data/gamedev interface config.xml), which the item
-- sheet control tints armour icons with, so the names are drawn in the colour the icon will be.
local COLOUR_RGB = {
	[0] = "233 22 0 255", [1] = "220 140 50 255", [2] = "170 250 0 255", [3] = "0 215 120 255",
	[4] = "50 100 255 255", [5] = "170 55 110 255", [6] = "250 250 250 255", [7] = "80 80 120 255",
}
local DISABLED_COLOR = "110 110 110 255"

Craft.want = Craft.want or {}          -- { [statIndex] = true }
Craft.category = Craft.category or 5   -- melee weapons, the biggest group, as a starting point
Craft.origin = Craft.origin or 1       -- 1 is "any", else an origin index + 1
Craft.kind = Craft.kind or ""          -- "" is any kind, else an item kind such as "axe"
Craft.grade = Craft.grade or 0
Craft.eco = Craft.eco or ""
Craft.colour = Craft.colour or -1      -- the colour wanted, -1 for any; armour and jewellery only
Craft.message = nil                    -- shown in the results box when there are no recipes to list
Craft.balanced = Craft.balanced or false
Craft.special = Craft.special or false
Craft.plan = Craft.plan or nil         -- the chosen plan's sheet
Craft.filter = Craft.filter or ""      -- /craft <text>, narrowing the plan list
Craft.results = Craft.results or nil
Craft.page = Craft.page or 1           -- which four of the ten recipes are on screen
Craft.pruned = false
Craft.statSlots = {}                   -- slot -> stat index, as drawn
Craft.planList = {}                    -- combo line -> plan sheet, as drawn
Craft.originList = {}                  -- combo line -> origin index, as drawn
Craft.kindList = {}                    -- combo line -> item kind, as drawn

local function esc(text)
	text = string.gsub(tostring(text or ""), "&", "&amp;")
	text = string.gsub(text, "<", "&lt;")
	text = string.gsub(text, ">", "&gt;")
	return (string.gsub(text, '"', "&quot;"))
end

-- The pin / unpin picture buttons, copying the Mod Menu's buttons: the game toolbar's TB_over.tga as
-- the hover highlight, one texture for the normal and pushed states. pin_off.tga (a pin standing) is
-- Pin, pin_on.tga (a pin pushed in) is Unpin. 19 pixels square (the 32 pixel atlas picture scaled),
-- at the top right of the preview and of each pinned section's name row, centred where the first
-- 24 pixel version sat.
local PIN_BTN = 19
local PIN_OFF, PIN_ON = "pin_off.tga", "pin_on.tga"
local function pinButton(id, texture, params, tooltip, x, y)
	return string.format([[
		<ctrl type="button" id="%s" button_type="push_button" posref="TR TR" x="-%d" y="%d" scale="true" w="%d" h="%d"
			tx_over="TB_over.tga" tx_normal="%s" tx_pushed="%s"
			color="255 255 255 255" col_over="255 255 255 255" col_pushed="255 255 255 192"
			global_color_normal="false" global_color_pushed="false" global_color_over="false"
			onclick_l="lua" params_l="%s" tooltip="%s" active="false" />]],
		id, x, y, PIN_BTN, PIN_BTN, texture, texture, params, esc(tooltip))
end

-- The pinned recipes window. Its own builder: tabs as the Harvest Tracker draws them, a type drop
-- down, then one dark box of rows drawn like the BEST RECIPES rows.
local function pinnedXml()
	local x = {}
	local function add(s) table.insert(x, s) end
	add(string.format([[
<group type="container" id="craft_pinned" x="1140" y="-80" w="%d" h="%d" posref="TL TL"
	title="%s" global_color="true" header_color="UI:SAVE:WIN:COLORS:COM"
	movable="true" resizer="true" openable="false" opened="true" active="false" savable="true"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" sizeref="hw" w="0" h="0" posref="TL TL">]],
		PIN_W, PIN_H, esc(mod:t("pinned_title")), PIN_W, PIN_W, PIN_H, PIN_H))
	-- The tab bar is the tracker's: a tab group whose buttons each point at an empty pane, with the
	-- content drawn once below and told which tab was clicked.
	for i = 1, #CATEGORIES do
		add(string.format('\t\t<group id="pnpane%d" posref="TL TL" w="0" h="0" />', i - 1))
	end
	add(string.format('\t\t<group type="tab" id="tabs" child_resize_w="true" h="24" posref="TL TL" x="%d" y="%d">', PAD, PIN_TABS_Y))
	for i, key in ipairs(CATEGORIES) do
		add(string.format([[
			<ctrl style="tab_button_new" id="tab%d" %s group="ui:interface:craft_pinned:content:pnpane%d"
				hardtext="%s" onclick_l="lua" params_l="Craft:setPinTab(%d, true)" />]],
			i - 1, i == 1 and 'x="0" posref="TL TL"' or string.format('posparent="tab%d"', i - 2), i - 1,
			esc(mod:t("category." .. key)), i))
	end
	add("\t\t</group>")
	-- The type drop down, built like the main window's selectors (a button over a dark inset that
	-- opens a menu; the game's combo_box is not used).
	add(string.format([[
		<view type="bitmap" id="pnkind_back" texture="W_box_blank.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" inherit_gc_alpha="true" />
		<view type="text" id="pnkind_label" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" />
		<view type="bitmap" id="pnkind_arrow" texture="W_arrow_down_2.tga" posref="TL TL" x="%d" y="%d"
			scale="true" w="8" h="8" global_color="false" />
		<ctrl type="button" id="pnkind_open" button_type="push_button" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"
			color="0 0 0 0" col_over="255 255 255 30" col_pushed="255 255 255 30"
			global_color_normal="false" onclick_l="lua" params_l="Craft:openMenu('pinkind')" tooltip="" />]],
		PAD + 6, PIN_SEL_Y, 180, COMBO_H,
		PAD + 11, PIN_SEL_Y - 4, LABEL_COLOR,
		PAD + 6 + 180 - 13, PIN_SEL_Y - 6,
		PAD + 6, PIN_SEL_Y, 180, COMBO_H))
	add(string.format([[
		<view type="text" id="pn_empty" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]],
		PAD + 6, PIN_BOX_Y - 12, SMALL_COLOR))
	local rx = PAD + 6
	for r = 1, PIN_ROWS do
		local st = PIN_BOX_Y - (r - 1) * PIN_ROW_H        -- the section's top
		local sy = st - 28                                -- the slots' line
		local id = "pnb" .. r
		-- The section's frame: the nine bitmaps of inner_thin_border, inline as in the other windows.
		add(string.format([[
		<group id="%s_box" posref="TL TL" x="%d" y="%d" sizeref="w" w="-%d" h="%d" />
		<view type="bitmap" id="%s_bg" texture="W_box_blank.tga" posparent="%s_box" posref="MM MM"
			sizeref="hw" w="-8" h="-8" scale="true" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_tl" texture="W_box_top_left.tga" posparent="%s_box" posref="TL TL" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_tr" texture="W_box_top_right.tga" posparent="%s_box" posref="TR TR" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_br" texture="W_box_bot_right.tga" posparent="%s_box" posref="BR BR" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_bl" texture="W_box_bot_left.tga" posparent="%s_box" posref="BL BL" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_t" texture="W_box_top.tga" posparent="%s_box" posref="TM TM"
			sizeref="w" w="-8" h="4" scale="true" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_b" texture="W_box_bot.tga" posparent="%s_box" posref="BM BM"
			sizeref="w" w="-8" h="4" scale="true" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_l" texture="W_box_left.tga" posparent="%s_box" posref="ML ML"
			sizeref="h" h="-8" w="4" scale="true" inherit_gc_alpha="true" active="false" />
		<view type="bitmap" id="%s_r" texture="W_box_right.tga" posparent="%s_box" posref="MR MR"
			sizeref="h" h="-8" w="4" scale="true" inherit_gc_alpha="true" active="false" />]],
			id, PAD, st, 2 * PAD, PIN_SECT_H,
			id, id, id, id, id, id, id, id, id, id, id, id, id, id, id, id, id, id))
		-- The plan's name across the top, the item's icon centred in the head column against the slot row,
		-- and READY / Outdated centred under it.
		add(string.format([[
		<view type="text" id="pn%d_name" posref="TL TL" x="%d" y="%d" fontsize="12" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />
		<view type="bitmap" id="pn%d_bg" texture="w_slot_item.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" global_color="false" active="false" />
		<ctrl type="sheet" id="pn%d_item" posref="TL TL" x="%d" y="%d" value="%sPN%d"
			onclick_r="open_help_auto" use_quality="false" use_quantity="false" active="false" />
		<view type="text" id="pn%d_ready" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />
		<view type="text" id="pn%d_note" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]],
			r, rx + 4, st - 8, TITLE_COLOR,
			r, rx + (RESULT_HEAD_W - SLOT) // 2, sy, SLOT, SLOT,
			r, rx + (RESULT_HEAD_W - SLOT) // 2, sy, DB, r,
			r, rx + RESULT_HEAD_W // 2, sy - SLOT - 2, MET_COLOR,
			r, rx + RESULT_HEAD_W // 2, sy - SLOT - 2, VALUE_COLOR))
		-- A slot per material, with have/need under it (Lune : six, plus serres).
		for c = 1, MAT_SLOTS do
			local px = rx + RESULT_HEAD_W + (c - 1) * PIN_PITCH
			add(string.format([[
		<view type="bitmap" id="pn%dm%d_bg" texture="w_slot_item.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" global_color="false" active="false" />
		<ctrl type="sheet" id="pn%dm%d_slot" posref="TL TL" x="%d" y="%d" value="%sPN%dM%d"
			onclick_r="open_help_auto" use_quality="false" use_quantity="false" active="false" />
		<view type="text" id="pn%dm%d_count" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]],
				r, c, px, sy, SLOT, SLOT,
				r, c, px, sy, DB, r, c,
				r, c, px, sy - SLOT - 2, LABEL_COLOR))
		end
		-- The section's highlight (the recipe on show in the preview) and click target, as the results
		-- rows have them; the unpin button last, so it is above the click target.
		add(string.format([[
		<view type="bitmap" id="pnsel%d" texture="W_box_blank.tga" posparent="pnb%d_box" posref="MM MM"
			sizeref="hw" w="-8" h="-8" scale="true" global_color="false" color="255 190 0 40" active="false" />
		<ctrl type="button" id="pnrow%d" button_type="push_button" posparent="pnb%d_box" posref="MM MM"
			sizeref="hw" w="-8" h="-8" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"
			color="0 0 0 0" col_over="255 255 255 25" col_pushed="255 255 255 25"
			global_color_normal="false" onclick_l="lua" params_l="Craft:showPin(%d)" active="false" />
%s]],
			r, r,
			r, r, r,
			pinButton("pn" .. r .. "_unpin", PIN_ON, "Craft:unpin(" .. r .. ")", mod:t("unpin_tip"), PAD + 8, st - 5)))
	end
	-- Under the sections: what the question marks mean, and the page through the pins.
	add(string.format([[
		<view type="text" id="pn_unsure" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />
		<ctrl style="new_element_content" id="pn_next" posref="TR TR" x="-%d" y="%d"
			hardtext="%s" onclick_l="lua" params_l="Craft:turnPinPage(1)" active="false" />
		<view type="text" id="pn_page" posparent="pn_next" posref="ML MR" x="-6" y="1" fontsize="10"
			shadow="true" global_color="false" color="%s" hardtext="" active="false" />
		<ctrl style="new_element_content" id="pn_prev" posparent="pn_page" posref="ML MR" x="-6" y="-1"
			hardtext="%s" onclick_l="lua" params_l="Craft:turnPinPage(-1)" active="false" />
	</group>
</group>]],
		PAD + 6, PIN_PAGER_Y - 4, VALUE_COLOR,
		PAD + 6, PIN_PAGER_Y, esc(mod:t("page_next")), LABEL_COLOR, esc(mod:t("page_prev"))))
	return table.concat(x, "\n")
end

local function windowXml()
	local x = {}
	local function add(s) table.insert(x, s) end

	-- A titled section: heading, dark inset, and the nine bitmaps of inner_thin_border written
	-- inline (templates are not confirmed to resolve for XML parsed at runtime). Returns the y its
	-- contents start at.
	local function section(id, py, h, title)
		add(string.format([[
		<view type="text" id="%s_title" posref="TL TL" x="%d" y="%d" fontsize="12" shadow="true"
			global_color="false" color="%s" hardtext="%s" />
		<group id="%s_box" posref="TL TL" x="%d" y="%d" sizeref="w" w="-%d" h="%d" />
		<view type="bitmap" id="%s_bg" texture="W_box_blank.tga" posparent="%s_box" posref="MM MM"
			sizeref="hw" w="-8" h="-8" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_tl" texture="W_box_top_left.tga" posparent="%s_box" posref="TL TL" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_tr" texture="W_box_top_right.tga" posparent="%s_box" posref="TR TR" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_br" texture="W_box_bot_right.tga" posparent="%s_box" posref="BR BR" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_bl" texture="W_box_bot_left.tga" posparent="%s_box" posref="BL BL" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_t" texture="W_box_top.tga" posparent="%s_box" posref="TM TM"
			sizeref="w" w="-8" h="4" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_b" texture="W_box_bot.tga" posparent="%s_box" posref="BM BM"
			sizeref="w" w="-8" h="4" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_l" texture="W_box_left.tga" posparent="%s_box" posref="ML ML"
			sizeref="h" h="-8" w="4" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="%s_r" texture="W_box_right.tga" posparent="%s_box" posref="MR MR"
			sizeref="h" h="-8" w="4" scale="true" inherit_gc_alpha="true" />]],
			id, PAD, py, TITLE_COLOR, title,
			id, PAD, py - 16, 2 * PAD, h,
			id, id, id, id, id, id, id, id, id, id, id, id, id, id, id, id, id, id))
		return py - 16
	end

	-- A selector: a dark inset with the value in it and an arrow at the right, so it reads as
	-- something to open, and a button over the whole thing that opens the list.
	local function selector(which, px, py, w)
		add(string.format([[
		<view type="bitmap" id="%s_back" texture="W_box_blank.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" inherit_gc_alpha="true" active="false" />
		<view type="text" id="%s_label" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />
		<view type="bitmap" id="%s_arrow" texture="W_arrow_down_2.tga" posref="TL TL" x="%d" y="%d"
			scale="true" w="8" h="8" global_color="false" active="false" />
		<ctrl type="button" id="%s_open" button_type="push_button" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"
			color="0 0 0 0" col_over="255 255 255 30" col_pushed="255 255 255 30"
			global_color_normal="false" onclick_l="lua" params_l="Craft:openMenu('%s')" tooltip=""
			active="false" />]],
			which, px, py, w, COMBO_H,
			which, px + 5, py - 4, LABEL_COLOR,
			which, px + w - 13, py - 6,
			which, px, py, w, COMBO_H, which))
	end

	-- The database leaves, declared before the window that binds to them: setDbProp on a leaf that
	-- does not exist silently does nothing (docs/client_notes.md), so without these the result slots
	-- stay empty and the drop downs never report a choice.
	for r = 1, RESULTS do
		for c = 1, PART_SLOTS do
			add(string.format('<variable entry="%sR%dC%d:SHEET" type="sint32" value="0" />', DB, r, c))
		end
	end
	-- The preview's own slots: the item it builds, and the recipe's materials.
	add(string.format('<variable entry="%sITEM:SHEET" type="sint32" value="0" />', DB))
	-- The sheet control reads <value>:USER_COLOR when it is set up, and tints armour icons with it.
	add(string.format('<variable entry="%sITEM:USER_COLOR" type="sint32" value="0" />', DB))
	for c = 1, MAT_SLOTS do
		add(string.format('<variable entry="%sPV%d:SHEET" type="sint32" value="0" />', DB, c))
	end
	-- The pinned window's: each row's item (with the colour the sheet control tints armour with) and
	-- a slot per material.
	for r = 1, PIN_ROWS do
		add(string.format('<variable entry="%sPN%d:SHEET" type="sint32" value="0" />', DB, r))
		add(string.format('<variable entry="%sPN%d:USER_COLOR" type="sint32" value="0" />', DB, r))
		for c = 1, MAT_SLOTS do
			add(string.format('<variable entry="%sPN%dM%d:SHEET" type="sint32" value="0" />', DB, r, c))
		end
	end
	-- A menu per selector, declared empty and filled when it is opened: the same shape as the
	-- client's own search_command_add_menu, which its Lua fills line by line. A menu is not part of
	-- the interface tree, so it needs no <tree> of its own.
	for _, c in ipairs(SELECTORS) do
		add(string.format('<group type="menu" id="craft_%s_menu" options="context_menu_back" case_mode="0" />', c.id))
	end
	add('<group type="menu" id="craft_pinkind_menu" options="context_menu_back" case_mode="0" />')

	add(string.format([[
<group type="container" id="craft_main" x="340" y="-80" w="%d" h="%d" posref="TL TL"
	title="%s" global_color="true" header_color="UI:SAVE:WIN:COLORS:COM"
	movable="true" resizer="true" openable="false" opened="true" active="false" savable="true"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d">]],
		WIN_W, WIN_H, esc(mod:t("title")), WIN_W, WIN_W, WIN_H, WIN_H))
	add([[
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" sizeref="hw" w="0" h="0" posref="TL TL">]])

	-- PLAN: category, origin and the plan itself, then the slots that plan needs.
	local top = section("plan", PLAN_Y, PLAN_H, esc(mod:t("section.plan")))
	for _, c in ipairs(SELECTORS) do
		if c.row == "plan" then
			local py = top - 4 - ((c.line or 1) - 1) * 24
			selector(c.id, c.x, py, c.w)
		end
	end
	add(string.format([[
		<view type="text" id="plan_parts" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" />]], PAD + 6, top - 50, SMALL_COLOR))
	-- WANTED STATS: the stats this item uses, two to a row. Which ones exist depends on the plan,
	-- so all 18 slots are built and render() fills and hides them.
	top = section("stats", STATS_Y, STATS_H, esc(mod:t("section.want")))
	-- On the title row, where it costs no height: ticks every stat this item uses, or clears them.
	add(string.format([[
		<ctrl type="button" id="all_stats" button_type="toggle_button" posref="TR TR" x="-%d" y="%d"
			tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" tx_over="w_slot_on.tga"
			color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0"
			onclick_l="lua" params_l="Craft:toggleAllStats()" tooltip="%s" />
		<view type="text" id="all_stats_text" posparent="all_stats" posref="ML MR" x="-4" y="-1"
			fontsize="10" shadow="true" global_color="false" color="%s" hardtext="%s" />]],
		PAD + 6, STATS_Y + 2, esc(mod:t("all_stats_tip")), LABEL_COLOR, esc(mod:t("all_stats"))))
	for i = 1, STAT_SLOTS do
		local col, row = (i - 1) % STAT_COLS, (i - 1) // STAT_COLS
		local px = PAD + 6 + col * ((WIN_W - 2 * PAD - 12) / STAT_COLS)
		local py = top - 6 - row * STAT_PITCH
		add(string.format([[
		<ctrl type="button" id="stat%d" button_type="toggle_button" posref="TL TL" x="%d" y="%d"
			tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" tx_over="w_slot_on.tga"
			color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0"
			onclick_l="lua" params_l="Craft:toggleStat(%d)" active="false" />
		<view type="text" id="stat%d_text" posparent="stat%d" posref="MR ML" x="4" y="-1" color="%s"
			fontsize="10" shadow="true" hardtext="" active="false" />]],
			i, math.floor(px), py, i, i, i, LABEL_COLOR))
	end

	-- OPTIONS: grade and region as drop downs, then what "best" means and whether creature loot and
	-- mission materials count.
	top = section("options", OPTIONS_Y, OPTIONS_H, esc(mod:t("section.options")))
	for _, c in ipairs(SELECTORS) do
		if c.row == "options" then
			local py = top - 4 - ((c.line or 1) - 1) * 24
			selector(c.id, c.x, py, c.w)
		end
	end
	-- These two are an exclusive choice, which the style guide draws as radio buttons, and they keep
	-- the radio look through defense_style_button. They are toggle_button underneath because the
	-- client groups radio buttons by their parent, and every control here is a direct child of
	-- content (find() only reaches one level), so a radio pair would fight the grade drop down's
	-- neighbours. render() is the single source of truth for which one is pushed.
	add(string.format([[
		<ctrl style="defense_style_button" button_type="toggle_button" id="obj1" posref="TL TL" x="%d" y="%d" wmin="110"
			hardtext="%s" onclick_l="lua" params_l="Craft:setBalanced(0)" />
		<ctrl style="defense_style_button" button_type="toggle_button" id="obj2" posref="TL TL" x="%d" y="%d" wmin="110"
			hardtext="%s" onclick_l="lua" params_l="Craft:setBalanced(1)" />
		<ctrl type="button" id="special" button_type="toggle_button" posref="TL TL" x="%d" y="%d"
			tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" tx_over="w_slot_on.tga"
			color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0"
			onclick_l="lua" params_l="Craft:toggleSpecial()" tooltip="%s" />
		<view type="text" id="special_text" posparent="special" posref="MR ML" x="4" y="-1" color="%s"
			fontsize="10" shadow="true" hardtext="%s" />]],
		PAD + 6, top - 32, esc(mod:t("objective.best")),
		PAD + 122, top - 32, esc(mod:t("objective.balanced")),
		-- Short label, full sentence in the tooltip: there are 140 pixels between the box and the
		-- window edge here, and the whole sentence ran off the side.
		PAD + 244, top - 30, esc(mod:t("include_special")),
		LABEL_COLOR, esc(mod:t("include_special_short"))))

	-- RESULTS: one line per recipe, the numbers then an item slot per part. The slots are the game's
	-- own sheet control fed from UI:TEMP, so they draw the real item icon and its own help on right
	-- click.
	top = section("results", RESULTS_Y, RESULTS_H, esc(mod:t("section.results")))
	-- The parts the plan needs, each over the column of materials that fills it: on a line of its
	-- own under the plan they were orphaned, and here they say what each column is.
	for i = 1, PART_SLOTS do
		local px = PAD + 6 + RESULT_HEAD_W + (i - 1) * SLOT_PITCH
		add(string.format([[
		<view type="bitmap" id="part%d" posref="TL TL" x="%d" y="%d" w="%d" h="%d" scale="true"
			texture="blank.tga" global_color="false" active="false" />
		<view type="text" id="part%d_n" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />
		<ctrl type="button" id="part%d_tip" button_type="push_button" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"
			color="0 0 0 0" col_over="0 0 0 0" col_pushed="0 0 0 0" global_color_normal="false"
			tooltip="" active="false" />]],
			i, px, top - 8, PART_ICON_SIZE, PART_ICON_SIZE,
			i, px + PART_ICON_SIZE + 2, top - 6, LABEL_COLOR,
			i, px, top - 8, PART_ICON_SIZE, PART_ICON_SIZE))
	end
	-- Why there is nothing to list, when the search found no recipe of the colour asked for.
	add(string.format([[
		<view type="text" id="results_msg" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]], PAD + 6, top - 40, VALUE_COLOR))
	for r = 1, RESULTS do
		local py = top - 34 - (r - 1) * RESULT_PITCH
		add(string.format([[
		<view type="text" id="res%d_head" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" />]],
			r, PAD + 6, py - 10, VALUE_COLOR))
		-- Slots first, then the counts: a count drawn before the next slot was painted over by it,
		-- and an item slot covers the 40 pixels from its own corner whatever width it is given.
		for c = 1, PART_SLOTS do
			local px = PAD + 6 + RESULT_HEAD_W + (c - 1) * SLOT_PITCH
			add(string.format([[
		<view type="bitmap" id="bg%d_%d" posref="TL TL" x="%d" y="%d" w="%d" h="%d" scale="true"
			texture="w_slot_item.tga" global_color="false" active="false" />
		<ctrl type="sheet" id="slot%d_%d" posref="TL TL" x="%d" y="%d" value="%sR%dC%d"
			onclick_r="open_help_auto" use_quality="false" use_quantity="false" active="false" />]],
				r, c, px, py, SLOT, SLOT,
				r, c, px, py, DB, r, c))
		end
		for c = 1, PART_SLOTS do
			local px = PAD + 6 + RESULT_HEAD_W + (c - 1) * SLOT_PITCH
			add(string.format([[
		<view type="text" id="qty%d_%d" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]],
				r, c, px + SLOT + 2, py - 14, LABEL_COLOR))
		end
		-- The row's highlight, behind everything in it: it marks the recipe being previewed.
		add(string.format([[
		<view type="bitmap" id="rowsel%d" texture="W_box_blank.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" global_color="false" color="255 190 0 40" active="false" />]],
			r, PAD + 6, py, WIN_W - 2 * PAD - 20, SLOT))
		-- The whole row is a click target, under the slots so their own right click still opens the
		-- item's help: clicking a recipe previews the stats it would give.
		add(string.format([[
		<ctrl type="button" id="row%d" button_type="push_button" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"
			color="0 0 0 0" col_over="255 255 255 25" col_pushed="255 255 255 25"
			global_color_normal="false" onclick_l="lua" params_l="Craft:showRecipe(%d)" active="false" />]],
			r, PAD + 6, py, WIN_W - 2 * PAD - 20, SLOT, r))
	end

	-- On the BEST RECIPES title row, right of the title: opens the pinned recipes window. The pager
	-- sits at the other end of the same row.
	add(string.format([[
		<ctrl style="new_element_content" id="open_pins" posref="TL TL" x="%d" y="%d"
			hardtext="%s" onclick_l="lua" params_l="Craft:togglePinned()" tooltip="%s" />]],
		PAD + 118, RESULTS_Y + 2, esc(mod:t("pins_open")), esc(mod:t("pins_open_tip"))))

	-- No search button: every change re-runs the search, so the recipes always match the window.
	-- Under the box, the page through the ten the search keeps, and what the search did.
	add(string.format([[
		<ctrl style="new_element_content" id="page_next" posref="TR TR" x="-%d" y="%d"
			hardtext="%s" onclick_l="lua" params_l="Craft:turnPage(1)" active="false" />
		<view type="text" id="page_text" posparent="page_next" posref="ML MR" x="-6" y="1" fontsize="10"
			shadow="true" global_color="false" color="%s" hardtext="" active="false" />
		<ctrl style="new_element_content" id="page_prev" posparent="page_text" posref="ML MR" x="-6" y="-1"
			hardtext="%s" onclick_l="lua" params_l="Craft:turnPage(-1)" active="false" />]],
		PAD + 6, RESULTS_Y + 2, esc(mod:t("page_next")), LABEL_COLOR, esc(mod:t("page_prev"))))

	-- Lune : la recherche approfondie, sous la boite des recettes.
	add(string.format([[
		<view type="text" id="deep_text" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" />]], PAD + 6, PAGER_Y, SMALL_COLOR))

	add([[
	</group>
</group>]])

	-- The preview: one row per stat, each a label, the game's gauge and the number, the way the
	-- craft window shows an item before it is made. Opened by clicking a recipe.
	add(string.format([[
<group type="container" id="craft_preview" x="770" y="-80" w="%d" h="%d" posref="TL TL"
	title="%s" global_color="true" header_color="UI:SAVE:WIN:COLORS:COM"
	movable="true" resizer="true" openable="false" opened="true" active="false" savable="true"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" sizeref="hw" w="0" h="0" posref="TL TL">
		<view type="bitmap" id="pv_bg" texture="w_slot_item.tga" posref="TL TL" x="%d" y="-6"
			w="%d" h="%d" scale="true" global_color="false" />
		<ctrl type="sheet" id="pv_item" posref="TL TL" x="%d" y="-6" value="%sITEM"
			onclick_r="open_help_auto" use_quality="false" use_quantity="false" />
		<view type="text" id="pv_plan" posref="TL TL" x="%d" y="-10" fontsize="12" shadow="true"
			global_color="false" color="255 255 255 255" hardtext="" />
		<view type="text" id="pv_desc" posref="TL TL" x="%d" y="-28" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" />
%s
%s]],
		PREVIEW_W, PREVIEW_H, esc(mod:t("preview_title")),
		PREVIEW_W, PREVIEW_W, PREVIEW_H, PREVIEW_H,
		PAD, PREVIEW_ITEM, PREVIEW_ITEM,
		PAD, DB,
		PAD + PREVIEW_ITEM + 8, PAD + PREVIEW_ITEM + 8, SMALL_COLOR,
		pinButton("pv_pin", PIN_OFF, "Craft:togglePin()", mod:t("pin_tip"), PAD, -8),
		pinButton("pv_unpin", PIN_ON, "Craft:togglePin()", mod:t("unpin_tip"), PAD, -8)))
	-- The recipe itself, in a dark box like the game's own panels: one slot per part, with how
	-- many of it the plan takes.
	local matsTop = -6 - PREVIEW_ITEM - 10
	add(string.format([[
		<group id="pvmats_box" posref="TL TL" x="%d" y="%d" sizeref="w" w="-%d" h="%d" />
		<view type="bitmap" id="pvmats_bg" texture="W_box_blank.tga" posparent="pvmats_box" posref="MM MM"
			sizeref="hw" w="-8" h="-8" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_tl" texture="W_box_top_left.tga" posparent="pvmats_box" posref="TL TL" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_tr" texture="W_box_top_right.tga" posparent="pvmats_box" posref="TR TR" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_br" texture="W_box_bot_right.tga" posparent="pvmats_box" posref="BR BR" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_bl" texture="W_box_bot_left.tga" posparent="pvmats_box" posref="BL BL" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_t" texture="W_box_top.tga" posparent="pvmats_box" posref="TM TM"
			sizeref="w" w="-8" h="4" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_b" texture="W_box_bot.tga" posparent="pvmats_box" posref="BM BM"
			sizeref="w" w="-8" h="4" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_l" texture="W_box_left.tga" posparent="pvmats_box" posref="ML ML"
			sizeref="h" h="-8" w="4" scale="true" inherit_gc_alpha="true" />
		<view type="bitmap" id="pvmats_r" texture="W_box_right.tga" posparent="pvmats_box" posref="MR MR"
			sizeref="h" h="-8" w="4" scale="true" inherit_gc_alpha="true" />]],
		PAD, matsTop, 2 * PAD, PREVIEW_MATS))
	for c = 1, MAT_SLOTS do
		local px = PAD + 8 + (c - 1) * PREVIEW_PITCH
		add(string.format([[
		<view type="bitmap" id="pvbg%d" texture="w_slot_item.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" global_color="false" active="false" />
		<ctrl type="sheet" id="pvslot%d" posref="TL TL" x="%d" y="%d" value="%sPV%d"
			onclick_r="open_help_auto" use_quality="false" use_quantity="false" active="false" />]],
			c, px, matsTop - 8, SLOT, SLOT,
			c, px, matsTop - 8, DB, c))
	end
	for c = 1, MAT_SLOTS do
		add(string.format([[
		<view type="text" id="pvqty%d" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]],
			c, PAD + 8 + (c - 1) * PREVIEW_PITCH + SLOT + 2, matsTop - 22, LABEL_COLOR))
	end
	for i = 1, STAT_SLOTS do
		local py = -PREVIEW_TOP - (i - 1) * PREVIEW_ROW
		add(string.format([[
		<view type="text" id="pv%d_name" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />
		<view type="bitmap" id="pv%d_bg" posref="TL TL" x="%d" y="%d" w="%d" h="%d" scale="true"
			texture="w_slot_jauge_1_mini.tga" global_color="false" active="false" />
		<view type="bitmap" id="pv%d_fill" posref="TL TL" x="%d" y="%d" w="0" h="%d" scale="true"
			texture="w_jauge_fill_mini.tga" color="%s" global_color="false" active="false" />
		<view type="text" id="pv%d_value" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" active="false" />]],
			i, PAD, py - 1, LABEL_COLOR,
			i, BAR_X, py, BAR_W, BAR_H,
			i, BAR_X + 2, py - 1, BAR_H - 4, VALUE_COLOR,
			i, BAR_X + BAR_W + 8, py - 1, LABEL_COLOR))
	end
	add([[
	</group>
</group>]])
	add(pinnedXml())
	add([[
<tree node="craft_main" />
<tree node="craft_preview" />
<tree node="craft_pinned" />]])
	return table.concat(x, "\n")
end

mod:addUI(windowXml())

---------------------------------------------------------------------------------------------------
-- Drawing

local function win()
	return getUI("ui:interface:craft_main")
end

local function previewWindow()
	return getUI("ui:interface:craft_preview")
end

-- Defined further down, next to the handler it registers; declared here because render() calls it.

-- Windows cannot be rebuilt in a session, so after /luaReload the window may be an older layout:
-- every control is checked before it is used.
local function content()
	local w = win()
	if w == nil then return nil end
	local ok, group = pcall(function() return w:find("content") end)
	if not ok then return nil end
	return group
end

local function el(group, id)
	local ok, view = pcall(function() return group:find(id) end)
	if ok then return view end
	return nil
end

local function setText(group, id, text)
	local view = el(group, id)
	if view then view.hardtext = text or "" end
	return view
end

local function setActive(group, id, on)
	local view = el(group, id)
	if view then view.active = on and true or false end
	return view
end

-- The views that carry a colour are drawn global_color="false", so the tint is theirs to set.
local function setColour(group, id, rgb)
	local view = el(group, id)
	if view then view.color = rgb end
	return view
end

-- Fills one drop down and leaves the given line selected. The client's own Lua does exactly this
-- (resetTexts, then addText per line); ucstring() is used where it exists, since older clients
-- wanted one and this one may not.
-- Draws one selector: the arrows, the value between them, and the button over it that opens the
-- list. There is no drop down widget here any more - see the comment on SELECTORS.
local function showChoice(group, id, lines, selected, label)
	for _, suffix in ipairs({ "_back", "_label", "_arrow", "_open" }) do
		setActive(group, id .. suffix, true)
	end
	setText(group, id .. "_label", label or lines[selected or 1] or "")
end

-- Whether a plan passes the selectors. skip names one to leave out, which is how a selector's own
-- list is worked out: the kinds on offer are the kinds there would be if no kind were chosen
-- ("work out availability ignoring the filter being drawn", docs/ui_style.md). The text from
-- /craft counts for all of them, so no selector can offer a choice that empties the plan list.
local function planAllowed(sheet, plan, skip)
	if (plan.t or 0) + 1 ~= Craft.category then return false end
	if skip ~= "org" and Craft.origin ~= 1 and plan.o ~= Craft.origin - 1 then return false end
	if skip ~= "kind" and Craft.kind ~= "" and plan.y ~= Craft.kind then return false end
	local needle = string.lower(Craft.filter or "")
	if needle ~= "" then
		local name = string.lower(Craft.name(plan.i))
		if not (string.find(name, needle, 1, true) or string.find(string.lower(sheet), needle, 1, true)) then
			return false
		end
	end
	return true
end

-- The plans the drop downs currently allow: the chosen category and origin, narrowed further by
-- /craft <text> when one was given, sorted by name.
function Craft.visiblePlans()
	local out = {}
	if not Craft.load() then return out end
	for sheet, plan in pairs(CraftData.plans) do
		if planAllowed(sheet, plan, nil) then
			out[#out + 1] = { sheet = sheet, plan = plan, name = Craft.name(plan.i) }
		end
	end
	table.sort(out, function(a, b)
		if a.name == b.name then return a.sheet < b.sheet end
		return ModLoader.sortKey(a.name) < ModLoader.sortKey(b.name)
	end)
	return out
end

-- The origins any plan in the chosen category actually uses, so the drop down never offers one
-- that would empty the plan list ("only offer what is there", docs/ui_style.md).
-- The kinds of item the chosen category and origin can make, sorted by their name. As with the
-- origins, a kind that no plan here builds is not offered.
function Craft.visibleKinds()
	local out, seen = { "" }, {}
	if not Craft.load() then return out end
	for sheet, plan in pairs(CraftData.plans) do
		if plan.y and not seen[plan.y] and planAllowed(sheet, plan, "kind") then
			seen[plan.y] = true
			out[#out + 1] = plan.y
		end
	end
	table.sort(out, function(a, b)
		if a == "" then return true end
		if b == "" then return false end
		return ModLoader.sortKey(mod:t("kind." .. a)) < ModLoader.sortKey(mod:t("kind." .. b))
	end)
	return out
end

function Craft.visibleOrigins()
	local seen, out = {}, { 1 }
	if not Craft.load() then return out end
	for sheet, plan in pairs(CraftData.plans) do
		if not seen[plan.o] and planAllowed(sheet, plan, "org") then
			seen[plan.o] = true
			out[#out + 1] = plan.o + 1
		end
	end
	table.sort(out)
	return out
end

-- The lines each selector offers, and which of them is current. One place for it, because the
-- window draws them and the menus list them.
function Craft.optionLines(which)
	if which == "cat" then
		local lines = {}
		for i, key in ipairs(CATEGORIES) do lines[i] = mod:t("category." .. key) end
		return lines, Craft.category
	elseif which == "org" then
		Craft.originList = Craft.visibleOrigins()
		local lines, at = {}, 1
		for i, index in ipairs(Craft.originList) do
			if index == 1 then
				lines[i] = mod:t("origin.any")
			else
				lines[i] = mod:t("origin." .. string.lower(CraftData.origins[index - 1] or "common"))
			end
			if index == Craft.origin then at = i end
		end
		return lines, at
	elseif which == "kind" then
		Craft.kindList = Craft.visibleKinds()
		local lines, at = {}, 1
		for i, kind in ipairs(Craft.kindList) do
			lines[i] = kind == "" and mod:t("kind.any") or mod:t("kind." .. kind)
			if kind == Craft.kind then at = i end
		end
		return lines, at
	elseif which == "plan" then
		local plans = Craft.visiblePlans()
		Craft.planList = {}
		local lines, at = {}, 0
		for i, entry in ipairs(plans) do
			Craft.planList[i] = entry.sheet
			lines[i] = entry.name
			if entry.sheet == Craft.plan then at = i end
		end
		return lines, at
	elseif which == "pinkind" then
		Craft.pinKindList = Craft.pinKinds(Craft.pinTab or 1)
		local lines, at = {}, 1
		for i, kind in ipairs(Craft.pinKindList) do
			lines[i] = kind == "" and mod:t("kind.any") or mod:t("kind." .. kind)
			if kind == Craft.pinKind then at = i end
		end
		return lines, at
	elseif which == "grade" then
		local lines, at = {}, 1
		for i, energy in ipairs(GRADES) do
			lines[i] = energy == 0 and mod:t("grade.any") or mod:t("grade." .. energy)
			if energy == Craft.grade then at = i end
		end
		return lines, at
	elseif which == "eco" then
		local lines, at = {}, 1
		for i, letter in ipairs(ECOS) do
			lines[i] = letter == "" and mod:t("eco.any") or mod:t("eco." .. letter)
			if letter == Craft.eco then at = i end
		end
		return lines, at
	elseif which == "colour" then
		local lines, at = {}, 1
		for i, colour in ipairs(COLOUR_OPTIONS) do
			lines[i] = colour == -1 and mod:t("colour.any") or mod:t("colour." .. colour)
			if colour == Craft.colour then at = i end
		end
		return lines, at
	end
	return {}, 1
end

-- Sets the plan without drawing, dropping the wanted stats the new item cannot use.
local function selectPlan(sheet)
	Craft.plan = sheet
	Craft.results, Craft.used, Craft.pruned = nil, nil, false
	local plan = sheet and CraftData and CraftData.plans[sheet]
	if plan then
		local used = Craft.itemStats(plan)
		local keep = {}
		for _, stat in ipairs(used) do
			if Craft.want[stat] then keep[stat] = true end
		end
		Craft.want = keep
	end
end

function Craft:render()
	local group = content()
	if group == nil then return end
	-- The loader builds the window after running this file, so the observers cannot be registered
	-- at load time. Doing it here costs nothing (each one is removed first) and means they are in
	-- place however the window was first opened.

	-- PLAN: the three drop downs, then the slots the chosen plan needs.
	local categories, categoryAt = Craft.optionLines("cat")
	showChoice(group, "cat", categories, categoryAt)
	local kindNames, kindAt = Craft.optionLines("kind")
	showChoice(group, "kind", kindNames, kindAt)
	local originNames, originAt = Craft.optionLines("org")
	showChoice(group, "org", originNames, originAt)

	local planNames, planAt = Craft.optionLines("plan")
	-- Nothing should have to be typed to get going: if the category and origin leave any plans at
	-- all and none is chosen, the first is. Showing a name in the selector while no plan was
	-- actually chosen left the stats list empty with no way to tell why.
	if planAt == 0 and #Craft.planList > 0 then
		selectPlan(Craft.planList[1])
		planAt = 1
	end
	if #planNames == 0 then planNames[1] = mod:t("no_plan") end
	-- With arrows there is no list on screen, so the label carries the position as well.
	local planLabel = planNames[planAt > 0 and planAt or 1] or ""
	if #Craft.planList > 0 then
		planLabel = string.format("%s  (%d/%d)", planLabel, planAt > 0 and planAt or 1, #Craft.planList)
	end
	showChoice(group, "plan", planNames, planAt > 0 and planAt or 1, planLabel)

	local plan = Craft.plan and CraftData and CraftData.plans[Craft.plan]
	for i = 1, PART_SLOTS do
		local pq = plan and plan.p[i]
		local icon = setActive(group, "part" .. i, pq ~= nil)
		setActive(group, "part" .. i .. "_n", pq ~= nil)
		-- The part is named by a tooltip on an invisible button over the icon, as the shop's slots
		-- do it: a tooltip is a control's property, and a bitmap is a view, which the client
		-- refuses outright ("Property 'tooltip' not found ... of type CViewBitmap").
		local tip = setActive(group, "part" .. i .. "_tip", pq ~= nil)
		if pq then
			if icon then icon.texture = PART_ICONS[pq[1]] or "ico_toolbox.tga" end
			if tip then tip.tooltip = bulle(Craft.partName(pq[1])) end
			setText(group, "part" .. i .. "_n", tostring(pq[2]))
		end
	end
	if plan then
		-- Nothing on this row but the part icons. The origin is named by its own selector just
		-- above, and the word sat on top of the icons.
		setText(group, "plan_parts", "")
		-- The name can be longer than the selector, which clips it, so the whole of it is a
		-- tooltip on the button that opens the list.
		local opener = el(group, "plan_open")
		if opener then opener.tooltip = bulle(Craft.name(plan.i)) end
	else
		setText(group, "plan_parts", Craft.load() and mod:t("no_plan_hint") or Craft.status())
	end

	-- OPTIONS: the grade and region drop downs.
	local gradeNames, gradeAt = Craft.optionLines("grade")
	showChoice(group, "grade", gradeNames, gradeAt)
	local ecoNames, ecoAt = Craft.optionLines("eco")
	showChoice(group, "eco", ecoNames, ecoAt)
	-- Only armour and jewellery come out a colour. For anything else the selector is greyed, reads
	-- Any, and cannot be opened: a choice that the search would ignore is worse than none offered.
	local colourNames, colourAt = Craft.optionLines("colour")
	local canColour = Craft.hasColour(plan)
	showChoice(group, "colour", colourNames, colourAt, not canColour and mod:t("colour.any") or nil)
	setActive(group, "colour_open", canColour)
	setActive(group, "colour_arrow", canColour)
	-- The chosen colour names itself in its own tint, as the recipe lines do.
	setColour(group, "colour_label", canColour and (COLOUR_RGB[Craft.colour] or LABEL_COLOR)
		or DISABLED_COLOR)

	-- WANTED STATS: only the ones this item uses, packed from the first slot.
	Craft.statSlots = {}
	if plan then
		local used = Craft.itemStats(plan)
		for i, stat in ipairs(used) do
			if i <= STAT_SLOTS then Craft.statSlots[i] = stat end
		end
	end
	local every, ticked = 0, 0
	for _, stat in ipairs(Craft.statSlots) do
		every = every + 1
		if Craft.want[stat] then ticked = ticked + 1 end
	end
	local all = el(group, "all_stats")
	if all then all.pushed = (every > 0 and ticked == every) end

	for slot = 1, STAT_SLOTS do
		local stat = Craft.statSlots[slot]
		local button = setActive(group, "stat" .. slot, stat ~= nil)
		setActive(group, "stat" .. slot .. "_text", stat ~= nil)
		if stat then
			if button then button.pushed = Craft.want[stat] and true or false end
			setText(group, "stat" .. slot .. "_text", Craft.statName(stat))
		end
	end

	for i = 1, 2 do
		local button = el(group, "obj" .. i)
		if button then button.pushed = ((i == 2) == (Craft.balanced and true or false)) end
	end
	local special = el(group, "special")
	if special then special.pushed = Craft.special and true or false end

	-- RESULTS
	local pages = Craft.results and math.max(1, math.ceil(#Craft.results / RESULTS)) or 1
	if Craft.page > pages then Craft.page = pages end
	for r = 1, RESULTS do
		local at = (Craft.page - 1) * RESULTS + r
		local entry = Craft.results and Craft.results[at]
		if entry then
			setText(group, "res" .. r .. "_head", mod:t("result_head", at, Craft.display(entry.min), entry.mean * 100))
		else
			setText(group, "res" .. r .. "_head", "")
		end
		setActive(group, "row" .. r, entry ~= nil)
		setActive(group, "rowsel" .. r, entry ~= nil and Craft.shown == at)
		for c = 1, PART_SLOTS do
			local pick = entry and entry.picks[c]
			setActive(group, "bg" .. r .. "_" .. c, pick ~= nil)
			setActive(group, "slot" .. r .. "_" .. c, pick ~= nil)
			setActive(group, "qty" .. r .. "_" .. c, pick ~= nil)
			if pick then
				setDbProp(DB .. "R" .. r .. "C" .. c .. ":SHEET", getSheetId(pick.cand.keys[1] .. ".sitem"))
				setText(group, "qty" .. r .. "_" .. c, Craft.pickQty(pick))
			else
				setDbProp(DB .. "R" .. r .. "C" .. c .. ":SHEET", 0)
			end
		end
	end

	-- A preview on screen belongs to the results that were showing when it was opened.
	if Craft.shown and (Craft.results == nil or Craft.results[Craft.shown] == nil) then
		Craft.shown = nil
		local pw = previewWindow()
		if pw then pw.active = false end
	end
	Craft:renderPreview()

	-- The pager, shown whenever there are recipes at all: it says how many the search kept as well
	-- as which of them are on screen, and hiding it when they happened to fit one page made the
	-- count disappear just when it was most useful.
	local any = Craft.results ~= nil and #Craft.results > 0
	for _, id in ipairs({ "page_prev", "page_text", "page_next" }) do setActive(group, id, any) end
	if any then
		local first = (Craft.page - 1) * RESULTS + 1
		local last = math.min(#Craft.results, Craft.page * RESULTS)
		setText(group, "page_text", mod:t("page", first, last, #Craft.results))
	end

	-- Whether the search was exhaustive is in /craft debug rather than on screen: on the window it
	-- only ever overlapped the section title.
	setText(group, "deep_text", Craft.deepText())
end

---------------------------------------------------------------------------------------------------
-- Handlers

-- Every change re-runs the search. There is no search button: a window that shows recipes for
-- filters you have since changed is worse than a short wait, and a search costs milliseconds.
local function refresh()
	-- A filter change can leave no plan chosen. The window shows the first one on offer as
	-- chosen, so it is chosen here too, before deciding whether to search: otherwise the ticks
	-- stay on and the recipes vanish.
	if Craft.plan == nil and Craft.load() then
		local first = Craft.visiblePlans()[1]
		if first then selectPlan(first.sheet) end
	end
	if Craft.plan and next(Craft.want) then
		Craft:run()
	else
		Craft:render()
	end
end

function Craft:toggleStat(slot)
	local stat = Craft.statSlots[slot]
	if stat == nil then return end
	Craft.want[stat] = (not Craft.want[stat]) or nil
	refresh()
end

-- Every stat this item uses, or none of them: whichever the tick box is not already showing.
function Craft:toggleAllStats()
	local every, ticked = 0, 0
	for _, stat in ipairs(Craft.statSlots) do
		every = every + 1
		if Craft.want[stat] then ticked = ticked + 1 end
	end
	local want = {}
	if ticked < every then
		for _, stat in ipairs(Craft.statSlots) do want[stat] = true end
	end
	Craft.want = want
	refresh()
end

function Craft:setBalanced(on)
	Craft.balanced = (on == 1)
	refresh()
end

function Craft:toggleSpecial()
	Craft.special = not Craft.special
	refresh()
end

-- Chooses a plan, clearing the wanted stats the new item cannot use.
function Craft:choose(sheet)
	selectPlan(sheet)
	refresh()
end

-- After the race or the item type changes: keep the plan when the new choice still allows it,
-- else the same item for the new race (the race is the sheet's third letter: bcfmea15_3 is the
-- Fyros amplifier, bcmmea15_3 the Matis one), else the first plan on offer.
local function keepOrMatchPlan()
	local current = Craft.plan
	local plan = current and CraftData and CraftData.plans[current]
	if plan and planAllowed(current, plan, nil) then
		refresh()
		return
	end
	local match = nil
	if current then
		for _, entry in ipairs(Craft.visiblePlans()) do
			if entry.sheet:sub(1, 2) == current:sub(1, 2) and entry.sheet:sub(4) == current:sub(4) then
				match = entry.sheet
				break
			end
		end
	end
	Craft:choose(match)
end

-- A selector changed, by arrow or by a line clicked in its menu.
function Craft:pick(which, line)
	local group = content()
	if group == nil then return end
	if which == "cat" then
		if line == Craft.category then return end
		Craft.category = line
		Craft.origin = 1                      -- the old origin may not exist in this category
		Craft.kind = ""                       -- nor the old kind: an axe is not an armour piece
		Craft:choose(nil)
	elseif which == "kind" then
		local kind = Craft.kindList[line]
		if kind == nil or kind == Craft.kind then return end
		Craft.kind = kind
		keepOrMatchPlan()
	elseif which == "org" then
		local origin = Craft.originList[line]
		if origin == nil or origin == Craft.origin then return end
		-- The kinds on offer depend on the origin, so a kind it does not have is dropped.
		Craft.origin = origin
		local keep = false
		for _, kind in ipairs(Craft.visibleKinds()) do
			if kind == Craft.kind then keep = true end
		end
		if not keep then Craft.kind = "" end
		keepOrMatchPlan()
	elseif which == "plan" then
		local sheet = Craft.planList[line]
		if sheet == nil or sheet == Craft.plan then return end
		Craft:choose(sheet)
	elseif which == "grade" then
		local grade = GRADES[line] or 0
		if grade == Craft.grade then return end
		Craft.grade = grade
		refresh()
	elseif which == "eco" then
		local eco = ECOS[line] or ""
		if eco == Craft.eco then return end
		Craft.eco = eco
		refresh()
	elseif which == "colour" then
		local colour = COLOUR_OPTIONS[line] or -1
		if colour == Craft.colour then return end
		Craft.colour = colour
		refresh()
	end
end

-- The recipe the preview shows: a row of the search results, or a pinned recipe rebuilt from its pin
-- (Craft.pvPin, set by clicking a pinned row). Returns the plan's sheet key, its plan and the entry.
local function currentRecipe()
	if Craft.pvPin then return Craft.pvPin.sheet, Craft.pvPin.plan, Craft.pvPin.entry end
	local entry = Craft.results and Craft.shown and Craft.results[Craft.shown]
	local plan = Craft.plan and CraftData and CraftData.plans[Craft.plan]
	return Craft.plan, plan, entry
end

-- Draws the chosen recipe: every stat the item uses, as a gauge and a number out of 100. The
-- numbers are the same ones the game's own craft window previews, so they can be read side by side.
function Craft:renderPreview()
	local w = previewWindow()
	if w == nil then return end
	local ok, group = pcall(function() return w:find("content") end)
	if not ok or group == nil then return end
	local sheet, plan, entry = currentRecipe()
	local used = Craft.pvPin and Craft.pvPin.used or Craft.used
	if entry == nil or plan == nil or used == nil then
		setText(group, "pv_plan", "")
		setText(group, "pv_desc", "")
		setActive(group, "pv_pin", false)
		setActive(group, "pv_unpin", false)
		setDbProp(DB .. "ITEM:SHEET", 0)
		for c = 1, MAT_SLOTS do
			for _, id in ipairs({ "pvbg", "pvslot", "pvqty" }) do setActive(group, id .. c, false) end
			setDbProp(DB .. "PV" .. c .. ":SHEET", 0)
		end
		for i = 1, STAT_SLOTS do
			for _, suffix in ipairs({ "_name", "_bg", "_fill", "_value" }) do
				setActive(group, "pv" .. i .. suffix, false)
			end
		end
		return
	end
	setText(group, "pv_plan", Craft.name(plan.i))
	setText(group, "pv_desc", Craft.description(plan.i))
	-- One button or the other, so the label never has to be changed on a live control.
	local pinned = Craft.findPin(Craft.pinKey(Craft.pinFromEntry(sheet, plan, entry))) ~= nil
	setActive(group, "pv_pin", not pinned)
	setActive(group, "pv_unpin", pinned)
	-- The sheet control takes its tint from USER_COLOR when it sets itself up from SHEET, so the
	-- colour goes in first. The sheet is then cleared and set again: two recipes for one item differ
	-- only in colour, so without a change to SHEET the control keeps the tint it set up with.
	setDbProp(DB .. "ITEM:USER_COLOR", entry.colour or 0)
	setDbProp(DB .. "ITEM:SHEET", 0)
	setDbProp(DB .. "ITEM:SHEET", getSheetId(plan.i .. ".sitem"))
	-- Lune : chaque materiau de la recette, deux pour une partie melangee.
	local mats = {}
	for _, pick in ipairs(entry.picks) do
		for _, m in ipairs(Craft.pickMats(pick)) do mats[#mats + 1] = m end
	end
	for c = 1, MAT_SLOTS do
		local m = mats[c]
		setActive(group, "pvbg" .. c, m ~= nil)
		setActive(group, "pvslot" .. c, m ~= nil)
		setActive(group, "pvqty" .. c, m ~= nil)
		if m then
			setDbProp(DB .. "PV" .. c .. ":SHEET", getSheetId(m.keys[1] .. ".sitem"))
			setText(group, "pvqty" .. c, string.format("%dx", m.units))
		else
			setDbProp(DB .. "PV" .. c .. ":SHEET", 0)
		end
	end
	for i = 1, STAT_SLOTS do
		local stat = used[i]
		local value = stat and entry.values[i] or nil
		for _, suffix in ipairs({ "_name", "_bg", "_fill", "_value" }) do
			setActive(group, "pv" .. i .. suffix, value ~= nil)
		end
		if value then
			setText(group, "pv" .. i .. "_name", Craft.statName(stat))
			setText(group, "pv" .. i .. "_value", string.format("%d/100", Craft.display(value)))
			local fill = el(group, "pv" .. i .. "_fill")
			if fill then fill.w = math.floor((BAR_W - 4) * math.max(0, math.min(1, value))) end
		end
	end
end

---------------------------------------------------------------------------------------------------
-- Pinned recipes
--
-- A pin is the whole recipe: the plan, and for each slot the set of materials the search accepted
-- (a candidate's sheet keys, which are equivalent) and how many are needed, plus the category and
-- kind of its item (for the window's tabs and type filter, and the 20-per-type limit). It is kept
-- through mod:saveData("pins", ...) as a plain list of tables, and holds the names it was pinned
-- under so a pin whose plan or material has since left the craft data can still be shown. Files from
-- 0.2.0 have no category or kind; those are worked out from the plan the first time they are shown.

local function pinnedWindow()
	return getUI("ui:interface:craft_pinned")
end

-- Keeps only what has the shape of a pin, whatever the file held.
local function cleanPins(raw)
	local out = {}
	if type(raw) ~= "table" then return out end
	for _, p in ipairs(raw) do
		if type(p) == "table" and type(p.plan) == "string" and type(p.slots) == "table" then
			local slots = {}
			for _, sl in ipairs(p.slots) do
				if type(sl) == "table" and type(sl.mats) == "table" then
					local mats = {}
					for _, m in ipairs(sl.mats) do
						if type(m) == "string" then mats[#mats + 1] = m end
					end
					slots[#slots + 1] = { part = tonumber(sl.part), need = math.max(0, tonumber(sl.need) or 0),
						mats = mats, name = type(sl.name) == "string" and sl.name or nil }
				end
			end
			out[#out + 1] = { plan = p.plan, item = type(p.item) == "string" and p.item or nil,
				name = type(p.name) == "string" and p.name or nil, colour = tonumber(p.colour), slots = slots,
				cat = tonumber(p.cat), kind = type(p.kind) == "string" and p.kind or nil }
		end
	end
	return out
end

-- The pins, read from the store on first use (a missing or unreadable file is no pins).
function Craft.getPins()
	if Craft.pins == nil then
		local ok, got = pcall(mod.loadData, mod, "pins")
		-- Lune : la premiere fois, les epingles du mod craft d'Atys Workshop qu'on remplace.
		if not (ok and type(got) == "table") then
			local okFile, chunk = pcall(loadfile, ModLoader.ROOT .. "saved/craft_pins.lua")
			if okFile and chunk then
				local okRun, old = pcall(chunk)
				ok, got = okRun, old
			end
		end
		Craft.pins = cleanPins(ok and got or nil)
	end
	return Craft.pins
end

local function savePins()
	pcall(mod.saveData, mod, "pins", Craft.getPins())
end

-- What makes two pins the same recipe: the plan, and each slot's quantity and accepted materials.
function Craft.pinKey(pin)
	local parts = { pin.plan }
	for _, sl in ipairs(pin.slots) do
		local mats = {}
		for i, m in ipairs(sl.mats) do mats[i] = m end
		table.sort(mats)
		parts[#parts + 1] = sl.need .. "x" .. table.concat(mats, ",")
	end
	return table.concat(parts, "|")
end

function Craft.findPin(key)
	for i, pin in ipairs(Craft.getPins()) do
		if Craft.pinKey(pin) == key then return i end
	end
	return nil
end

-- The pin for one recipe of the search: sheet is the plan's key, entry one of Craft.results.
function Craft.pinFromEntry(sheet, plan, entry)
	local slots = {}
	for _, pick in ipairs(entry.picks) do
		-- Lune : une entree par materiau ; une partie melangee en a deux, avec la meme partie.
		for _, m in ipairs(Craft.pickMats(pick)) do
			local mats = {}
			for i, key in ipairs(m.keys) do mats[i] = key end
			slots[#slots + 1] = { part = pick.part, need = m.units, mats = mats, name = Craft.name(mats[1]) }
		end
	end
	return { plan = sheet, item = plan.i, name = Craft.planName(sheet, plan), colour = entry.colour, slots = slots,
		cat = (plan.t or 0) + 1, kind = plan.y or "" }
end

-- What a pinned row is called: the line the recipe preview shows in grey under the item's name
-- ("Fyros Caster Gloves"), the same Craft.description the preview uses, and the item's name when the
-- data has no such line. (The client's own plan name, "Caster Gloves - Basic Quality", was tried and
-- is not what the user wants.)
function Craft.planName(sheet, plan)
	local text = Craft.description(plan.i)
	if text == nil or text == "" then text = Craft.name(plan.i) end
	return text
end

local function kindName(kind)
	if kind == nil or kind == "" then return mod:t("kind.any") end
	return mod:t("kind." .. kind)
end

-- A pin's category (1..5, the PLAN picker's) and kind. An older pin without them is worked out from
-- its plan and keeps the answer; one whose plan is gone and never stored them lands in the first
-- tab, under no kind, where it can at least be unpinned.
function Craft.pinCatKind(pin)
	if pin.cat == nil or pin.kind == nil then
		local plan = Craft.load() and CraftData.plans[pin.plan]
		if plan then
			pin.cat = pin.cat or ((plan.t or 0) + 1)
			pin.kind = pin.kind or plan.y or ""
		end
	end
	return pin.cat or 1, pin.kind or ""
end

-- The pins on show: the chosen tab's, narrowed to the chosen kind.
function Craft.pinView()
	local out = {}
	for _, pin in ipairs(Craft.getPins()) do
		local cat, kind = Craft.pinCatKind(pin)
		if cat == (Craft.pinTab or 1) and (Craft.pinKind == "" or kind == Craft.pinKind) then
			out[#out + 1] = pin
		end
	end
	return out
end

-- The drop down's kinds: Any, then the kinds of the tab's category (from the data, as the PLAN
-- picker has them, plus any a pin carries that the data no longer does), by name.
function Craft.pinKinds(cat)
	local seen, kinds = {}, {}
	if Craft.load() then
		for _, plan in pairs(CraftData.plans) do
			if (plan.t or 0) + 1 == cat and plan.y and not seen[plan.y] then
				seen[plan.y] = true
				kinds[#kinds + 1] = plan.y
			end
		end
	end
	for _, pin in ipairs(Craft.getPins()) do
		local c, k = Craft.pinCatKind(pin)
		if c == cat and k ~= "" and not seen[k] then
			seen[k] = true
			kinds[#kinds + 1] = k
		end
	end
	table.sort(kinds, function(a, b) return ModLoader.sortKey(kindName(a)) < ModLoader.sortKey(kindName(b)) end)
	table.insert(kinds, 1, "")
	return kinds
end

-- The recipe a pin stands for, rebuilt from the data the way a search result is: the numbers come
-- from Craft.predict over the pinned materials (the first of a slot's equivalents has the same stat
-- vector and colour as the rest). Returns sheet, plan, entry, used - or nil and a reason when the
-- plan or a material has left the data or the plan has changed shape.
function Craft.recipeFromPin(pin)
	if not Craft.load() then return nil, "stale" end
	local plan = CraftData.plans[pin.plan]
	if plan == nil then return nil, "stale" end
	-- Lune : les entrees d'une meme partie se suivent (deux pour un melange) ; une epingle d'avant,
	-- sans partie notee, en a une par partie.
	local picks, entryPicks = {}, {}
	local at = 1
	for i, pq in ipairs(plan.p) do
		local list, subs, need = {}, {}, 0
		while pin.slots[at] and (pin.slots[at].part == pq[1] or (pin.slots[at].part == nil and #subs == 0)) do
			local sl = pin.slots[at]
			if #sl.mats == 0 then return nil, "stale" end
			for _, m in ipairs(sl.mats) do
				if not CraftData.mats[m] then return nil, "stale" end
			end
			if Craft.materialStats(sl.mats[1], pq[1]) == nil then return nil, "stale" end
			local keys = {}
			for k, m in ipairs(sl.mats) do keys[k] = m end
			list[#list + 1] = { sl.mats[1], sl.need }
			subs[#subs + 1] = { keys = keys, units = sl.need }
			need = need + sl.need
			at = at + 1
			if sl.part == nil or #subs == 2 then break end
		end
		if #subs == 0 or need ~= pq[2] then return nil, "stale" end
		picks[pq[1]] = list
		local cand = { keys = subs[1].keys }
		if #subs == 2 then cand.mix = subs end
		entryPicks[i] = { part = pq[1], qty = pq[2], cand = cand }
	end
	if at <= #pin.slots then return nil, "stale" end
	local used, values = Craft.predict(plan, picks)
	return pin.plan, plan, { picks = entryPicks, values = values, colour = Craft.itemColour(plan, picks) }, used
end

-- The Pin / Unpin button on the preview: pins the recipe on show, or takes its pin away. A 21st pin
-- of one category and kind is refused with a message.
function Craft:togglePin()
	local sheet, plan, entry = currentRecipe()
	if entry == nil or plan == nil then return end
	local pin = Craft.pinFromEntry(sheet, plan, entry)
	local at = Craft.findPin(Craft.pinKey(pin))
	local added = false
	if at then
		table.remove(Craft.getPins(), at)
	else
		local same = 0
		for _, other in ipairs(Craft.getPins()) do
			local c, k = Craft.pinCatKind(other)
			if c == pin.cat and k == pin.kind then same = same + 1 end
		end
		if same >= PIN_MAX_PER_KIND then
			mod:say(mod:t("pin_limit", PIN_MAX_PER_KIND, mod:t("category." .. CATEGORIES[pin.cat]) .. " / " .. kindName(pin.kind)))
			return
		end
		table.insert(Craft.getPins(), pin)
		added = true
	end
	savePins()
	Craft:renderPreview()
	if added then
		-- The window follows the newest pin to its tab, with the type filter cleared so it shows.
		Craft.pinKind = ""
		Craft:setPinTab(pin.cat)
	else
		Craft:renderPinned()
	end
end

Craft.pinPage = Craft.pinPage or 1
Craft.pinKind = Craft.pinKind or ""

-- A tab clicked (fromClick: the client has already highlighted it) or chosen by the mod. The mod
-- asks the tab group to select a tab, which has not been seen to work in game; if that call is not
-- there the tab the client is showing stays the tab, so the highlight and the list never disagree.
function Craft:setPinTab(cat, fromClick)
	cat = tonumber(cat) or 1
	local shown = Craft.pinTabShown or 1
	if fromClick then
		Craft.pinTabShown = cat
	elseif cat ~= shown then
		local w = pinnedWindow()
		local ok = w ~= nil and pcall(function() w:find("content"):find("tabs"):select(cat - 1) end)
		if ok then Craft.pinTabShown = cat else cat = shown end
	end
	if cat ~= Craft.pinTab then
		Craft.pinKind = ""
		Craft.pinPage = 1
	end
	Craft.pinTab = cat
	Craft:renderPinned()
end

-- The type drop down chose a line (the list is Craft.pinKindList, as drawn when the menu opened).
function Craft:pickPinKind(line)
	local kind = Craft.pinKindList and Craft.pinKindList[line]
	if kind == nil or kind == Craft.pinKind then return end
	Craft.pinKind = kind
	Craft.pinPage = 1
	Craft:renderPinned()
end

-- The pin in a row of the page on show.
local function pinAtRow(row)
	return Craft.pinView()[(Craft.pinPage - 1) * PIN_ROWS + row]
end

-- The unpin button on a row of the pinned window.
function Craft:unpin(row)
	local pin = pinAtRow(row)
	if pin == nil then return end
	for i, other in ipairs(Craft.getPins()) do
		if other == pin then
			table.remove(Craft.getPins(), i)
			break
		end
	end
	savePins()
	-- A kind with nothing left in it goes back to Any rather than showing an empty list.
	if Craft.pinKind ~= "" and #Craft.pinView() == 0 then Craft.pinKind = "" end
	Craft:renderPreview()
	Craft:renderPinned()
end

function Craft:turnPinPage(delta)
	local pages = math.max(1, math.ceil(#Craft.pinView() / PIN_ROWS))
	local page = Craft.pinPage + delta
	if page < 1 then page = pages end
	if page > pages then page = 1 end
	Craft.pinPage = page
	Craft:renderPinned()
end

function Craft:togglePinned()
	local w = pinnedWindow()
	if w == nil then
		mod:say(mod:t("pins_no_window"))
		return
	end
	w.active = not w.active
	-- Opening starts from a fresh scan; closing lets go of the old one.
	Craft.lastSnap, Craft.pinJob = nil, nil
	Craft:renderPinned()
end

-- A pinned row clicked: fills the recipe preview exactly as clicking a results row does, from the
-- recipe rebuilt out of the pin. Clicking the one on show closes the preview again.
function Craft:showPin(row)
	local pin = pinAtRow(row)
	if pin == nil then return end
	local sheet, plan, entry, used = Craft.recipeFromPin(pin)
	if sheet == nil then
		mod:say(mod:t("pin_stale_msg"))
		return
	end
	local key = Craft.pinKey(pin)
	local pw = previewWindow()
	if Craft.pvPin and Craft.pvPin.key == key and pw and pw.active then
		pw.active = false
		Craft.pvPin = nil
	else
		Craft.pvPin = { key = key, sheet = sheet, plan = plan, entry = entry, used = used }
		Craft.shown = nil
		if pw then pw.active = true end
	end
	Craft:render()
	Craft:renderPinned()
end

local function setSheet(path, key)
	setDbProp(path, key and getSheetId(key .. ".sitem") or 0)
end

-- One pin row: the name, the item's icon, a slot per material with have / need under it. Returns
-- whether any count was unsure.
local function drawPin(group, r, pin, snapshot, haveData)
	local plan = haveData and CraftData.plans[pin.plan] or nil
	local stale = plan == nil
	for _, id in ipairs({ "_name", "_bg", "_item", "_unpin" }) do setActive(group, "pn" .. r .. id, true) end
	setActive(group, "pnrow" .. r, true)
	for _, piece in ipairs(BOX_PIECES) do setActive(group, "pnb" .. r .. "_" .. piece, true) end
	-- The full name; cut with an ellipsis only when it would run under the unpin button.
	local name = plan and Craft.planName(pin.plan, plan) or pin.name or pin.item or pin.plan
	-- An older pin stored the item's name; the plan's replaces it the next time the file is written.
	if plan and pin.name ~= name then pin.name = Craft.planName(pin.plan, plan) end
	if (utf8.len(name) or #name) > PIN_NAME_MAX then
		name = string.sub(name, 1, (utf8.offset(name, PIN_NAME_MAX) or PIN_NAME_MAX + 1) - 1) .. "..."
	end
	setText(group, "pn" .. r .. "_name", name)
	setDbProp(DB .. "PN" .. r .. ":USER_COLOR", pin.colour or 0)
	setDbProp(DB .. "PN" .. r .. ":SHEET", 0)
	if plan then setSheet(DB .. "PN" .. r .. ":SHEET", plan.i) end

	local ready, unsure = #pin.slots > 0, false
	for c = 1, MAT_SLOTS do
		local sl = pin.slots[c]
		for _, id in ipairs({ "_bg", "_slot", "_count" }) do
			setActive(group, "pn" .. r .. "m" .. c .. id, sl ~= nil)
		end
		if sl then
			local known = haveData
			for _, m in ipairs(sl.mats) do
				if not (haveData and CraftData.mats[m]) then known = false end
			end
			if not known then stale = true end
			local first = sl.mats[1]
			setSheet(DB .. "PN" .. r .. "M" .. c .. ":SHEET", (first and haveData and CraftData.mats[first]) and first or nil)
			local set = {}
			for _, m in ipairs(sl.mats) do set[m] = true end
			local have = Craft.haveUnits(set, snapshot)
			local met = have >= sl.need
			-- A scan that failed somewhere cannot say "none": an unmet count is then shown as unsure.
			local doubt = (not met) and not snapshot.reached
			if not met then ready = false end
			if doubt then unsure = true end
			setText(group, "pn" .. r .. "m" .. c .. "_count",
				string.format("%s/%d", doubt and (have == 0 and "?" or (have .. "+?")) or tostring(have), sl.need))
			setColour(group, "pn" .. r .. "m" .. c .. "_count", met and MET_COLOR or (doubt and VALUE_COLOR or LABEL_COLOR))
		else
			setDbProp(DB .. "PN" .. r .. "M" .. c .. ":SHEET", 0)
		end
	end
	if #pin.slots > MAT_SLOTS then ready = false end   -- slots that cannot be drawn are not known met
	-- One marker under the item icon, centred on it (about 6 pixels a character). A pin that has left
	-- the data says so instead of READY: it cannot be previewed or made from here.
	local function mark(id, text)
		local view = setText(group, "pn" .. r .. id, text)
		if view then view.x = PAD + 6 + RESULT_HEAD_W // 2 - 3 * (utf8.len(text) or #text) end
	end
	local showReady = ready and not stale
	setActive(group, "pn" .. r .. "_ready", showReady)
	setActive(group, "pn" .. r .. "_note", stale)
	mark("_ready", showReady and mod:t("pin_ready") or "")
	mark("_note", stale and mod:t("pin_stale") or "")
	local on = Craft.pvPin ~= nil and Craft.pvPin.key == Craft.pinKey(pin)
	local pw = previewWindow()
	setActive(group, "pnsel" .. r, on and pw ~= nil and pw.active)
	return unsure
end

local function hidePinRow(group, r)
	for _, id in ipairs({ "_name", "_bg", "_item", "_ready", "_note", "_unpin" }) do
		setActive(group, "pn" .. r .. id, false)
	end
	for _, piece in ipairs(BOX_PIECES) do setActive(group, "pnb" .. r .. "_" .. piece, false) end

	setActive(group, "pnrow" .. r, false)
	setActive(group, "pnsel" .. r, false)
	setDbProp(DB .. "PN" .. r .. ":SHEET", 0)
	for c = 1, MAT_SLOTS do
		for _, id in ipairs({ "_bg", "_slot", "_count" }) do
			setActive(group, "pn" .. r .. "m" .. c .. id, false)
		end
		setDbProp(DB .. "PN" .. r .. "M" .. c .. ":SHEET", 0)
	end
end

-- Draws the pinned window. Does nothing while it is closed, so a pin or unpin made with it shut
-- costs no scan; opening it draws. The first draw of a session opens on the tab of the newest pin.
function Craft:renderPinned()
	local w = pinnedWindow()
	if w == nil or not w.active then return end
	local ok, group = pcall(function() return w:find("content") end)
	if not ok or group == nil then return end
	local pins = Craft.getPins()
	if Craft.pinTab == nil then
		local last = pins[#pins]
		Craft:setPinTab(last and (Craft.pinCatKind(last)) or 1)
		return
	end
	local view = Craft.pinView()
	local pages = math.max(1, math.ceil(#view / PIN_ROWS))
	if Craft.pinPage > pages then Craft.pinPage = pages end
	local haveData = Craft.load()
	-- Draws from the last complete snapshot; one synchronous scan only when there is none yet (the
	-- window was just opened). The refresh in pinTick replaces it a slice of a pass at a time.
	if #view > 0 and Craft.lastSnap == nil then
		Craft.lastSnap = Craft.inventorySnapshot()
		local okScan, scanTick = pcall(getDbProp, "UI:VARIABLES:CURRENT_SERVER_TICK")
		Craft.pinLast = okScan and type(scanTick) == "number" and scanTick or nil
	end
	local snapshot = Craft.lastSnap or { counts = {}, reached = true }
	local anyUnsure = false
	for r = 1, PIN_ROWS do
		local pin = view[(Craft.pinPage - 1) * PIN_ROWS + r]
		if pin then
			if drawPin(group, r, pin, snapshot, haveData) then anyUnsure = true end
		else
			hidePinRow(group, r)
		end
	end
	setText(group, "pnkind_label", kindName(Craft.pinKind))
	local none = #view == 0
	setActive(group, "pn_empty", none)
	setText(group, "pn_empty", none and (#pins == 0 and mod:t("pin_empty") or mod:t("pin_none_here")) or "")
	setActive(group, "pn_unsure", anyUnsure)
	setText(group, "pn_unsure", anyUnsure and mod:t("pin_unsure") or "")
	setActive(group, "pn_page", #view > 0)
	setActive(group, "pn_prev", pages > 1)
	setActive(group, "pn_next", pages > 1)
	if #view > 0 then
		setText(group, "pn_page", mod:t("page", (Craft.pinPage - 1) * PIN_ROWS + 1,
			math.min(#view, Craft.pinPage * PIN_ROWS), #view))
	end
end

-- Clicking a recipe row previews it, and clicking the same row again closes the preview.
-- The row clicked is a row on screen; which recipe that is depends on the page.
function Craft:turnPage(delta)
	if Craft.results == nil then return end
	local pages = math.max(1, math.ceil(#Craft.results / RESULTS))
	local page = Craft.page + delta
	if page < 1 then page = pages end
	if page > pages then page = 1 end
	Craft.page = page
	Craft:render()
end

function Craft:showRecipe(row)
	local r = (Craft.page - 1) * RESULTS + row
	if Craft.results == nil or Craft.results[r] == nil then return end
	Craft.pvPin = nil
	local w = previewWindow()
	if Craft.shown == r and w and w.active then
		w.active = false
		Craft.shown = nil
		Craft:render()
		return
	end
	Craft.shown = r
	if w then w.active = true end
	Craft:render()
end

-- Opens a selector's list as a menu at the mouse. getUCtf8 wraps the text the way the client's own
-- scripts do; where that is not needed the plain string is used instead.
function Craft:openMenu(which)
	local menu = getUI("ui:interface:craft_" .. which .. "_menu")
	if menu == nil then
		mod:say(mod:t("no_menu"))
		return
	end
	local lines, at = Craft.optionLines(which)
	local ok, err = pcall(function()
		local root = menu:getRootMenu()
		root:reset()
		for i, line in ipairs(lines) do
			local text = line
			if type(getUCtf8) == "function" then
				local okc, wrapped = pcall(getUCtf8, line)
				if okc and wrapped ~= nil then text = wrapped end
			end
			-- The chosen line is marked so the list shows where you are.
			root:addLine(text, "lua", string.format("Craft:pickFromMenu('%s', %d)", which, i), "craft_" .. which .. i)
		end
		if #lines == 0 then
			root:addLine("-", "lua", "", "craft_" .. which .. "_empty")
		end
	end)
	if not ok then
		Craft.menuError = tostring(err)
		mod:say(mod:t("no_menu"))
		return
	end
	Craft.menuAt = at
	pcall(launchContextMenuInGame, "ui:interface:craft_" .. which .. "_menu")
end

-- A line was clicked: the same path a drop down choice takes.
function Craft:pickFromMenu(which, index)
	if which == "pinkind" then
		Craft:pickPinKind(index)
		return
	end
	Craft:pick(which, index)
end

function Craft:run()
	-- Lune : une nouvelle recherche remplace celle qui tournait encore.
	Craft.deep, Craft.deepNote = nil, nil
	if not Craft.load() then
		mod:say(Craft.status())
		return
	end
	local plan = Craft.plan and CraftData.plans[Craft.plan]
	if plan == nil then
		mod:say(mod:t("no_plan_hint"))
		return
	end
	local want, any = {}, false
	for stat in pairs(Craft.want) do
		want[stat] = 1.0
		any = true
	end
	if not any then
		mod:say(mod:t("pick_a_stat"))
		return
	end
	local filters = { special = Craft.special }
	if Craft.grade ~= 0 then filters.grade = Craft.grade end
	if Craft.eco ~= "" then
		-- A region also gets the common materials, which grow everywhere: picking Desert means
		-- "what I can harvest in the desert", not "desert only".
		filters.ecos = { [Craft.eco] = true, c = true }
	end
	-- Ignored by the search for a plan whose item gets no colour, so it is passed either way.
	if Craft.colour ~= -1 then filters.colour = Craft.colour end
	local results, pruned, err, used = Craft.search(plan, want, Craft.balanced, filters, TOP_RESULTS)
	if err then
		Craft.results, Craft.used = nil, nil
		mod:say(mod:t("err." .. err))
	else
		-- used is the stat order every result's values are in; the preview needs it.
		Craft.results, Craft.pruned, Craft.used = results, pruned, used
		Craft.page = 1
		Craft:startDeep(plan, want, Craft.balanced, filters, results)
	end
	Craft:render()
end

---------------------------------------------------------------------------------------------------
-- /craft [text]

-- /craft debug inv: for each inventory and each path it might live under, how many slots hold
-- something and a sample, so we learn which branch the client filled where - SERVER or LOCAL, and
-- only when the player is near the store. Read-only instrumentation for the pinned-recipe checklist.
local function debugInventories(self)
	for _, inv in ipairs(INVENTORIES) do
		for _, base in ipairs(inv.bases) do
			local filled, units, sample = 0, 0, nil
			local function see(sheet, qty)
				filled = filled + 1
				units = units + qty
				if sample == nil then
					local name = getSheetName and getSheetName(sheet) or tostring(sheet)
					sample = string.format("%s x%d", Craft.name(name), qty)
				end
			end
			if inv.animals then
				for a = 0, inv.animals - 1 do scanSlots(animalBase(base, a), inv.slots, see) end
			else
				scanSlots(base, inv.slots, see)
			end
			local prefix = string.match(base, "^(%u+):")
			self:say(string.format("%s (%s): %d slots, %d units%s", inv.id, prefix, filled, units,
				sample and (", e.g. " .. sample) or " (empty or not synced)"))
		end
	end
end

mod:onCommand("craft", function(self, args)
	local text = string.match(args or "", "^%s*(.-)%s*$")
	if text == "debug inv" then
		debugInventories(self)
		-- What the pinned window pays for each refresh, so the live update's cost is known in game.
		if os and os.clock then
			local from = os.clock()
			Craft.inventorySnapshot()
			self:say(string.format("one inventory snapshot: %.1f ms", (os.clock() - from) * 1000))
		end
		return
	end
	if text == "pins" then
		Craft:togglePinned()
		return
	end
	if text == "debug" then
		self:say(Craft.status())
		if Craft.error then self:say(self:t("last_error", Craft.error)) end
		-- The lists are the one part of this window that cannot be checked outside the game.
		local group = content()
		for _, c in ipairs(SELECTORS) do
			local menu = getUI("ui:interface:craft_" .. c.id .. "_menu")
			local lines = Craft.optionLines(c.id)
			self:say(string.format("%s: menu %s, %d options, label %q", c.id,
				menu and "found" or "MISSING", #lines,
				tostring(group and (group:find(c.id .. "_label").hardtext) or "")))
		end
		if Craft.menuError then self:say("last list error: " .. Craft.menuError) end
		local found = group and el(group, "page_text")
		self:say(Craft.pruned and mod:t("note.pruned") or mod:t("note.exhaustive"))
		self:say(string.format("recipes %d, page %d of %d, pager %s",
			Craft.results and #Craft.results or 0, Craft.page or 0,
			Craft.results and math.max(1, math.ceil(#Craft.results / RESULTS)) or 0,
			found and tostring(found.active) or "MISSING"))
		return
	end
	if text == "" then
		local w = win()
		if w then w.active = not w.active end
			Craft:render()
		return
	end
	if not Craft.load() then
		self:say(Craft.status())
		return
	end
	-- Text narrows the plan drop down rather than printing a list to chat. If exactly one plan in
	-- the whole data matches, it is chosen outright, category and origin following it.
	local matches = Craft.findPlans(text)
	if #matches == 0 then
		self:say(self:t("no_match", text))
		return
	end
	Craft.filter = text
	if #matches == 1 then
		local entry = matches[1]
		Craft.category = (entry.plan.t or 0) + 1
		Craft.origin = 1
		Craft:choose(entry.sheet)
		self:say(self:t("chosen", entry.name, entry.sheet))
	else
		-- Several: point the drop downs at the first one's category so the list is not empty.
		Craft.category = (matches[1].plan.t or 0) + 1
		Craft.origin = 1
		Craft:choose(nil)
		self:say(self:t("filtered", #matches, text))
	end
	local w = win()
	if w then w.active = true end
	Craft:render()
end)

-- The loader builds the window, restores whether it was open at logout, and only then starts the
-- mod. A window restored open has never been drawn: nothing had called render(), so it came up
-- with empty labels, no plan chosen and its controls still inactive from the XML, which is why
-- clicking in it did nothing until it was closed and reopened.
--
-- Only a window that is actually open is drawn here. Drawing a closed one would read the 330 KiB
-- data file at every login for players who never open it; /craft draws it when it opens.
local TICK = "UI:VARIABLES:CURRENT_SERVER_TICK"

-- The first draw after login, once there is a player to draw for. onStart runs inside the client's
-- own interface startup, and docs/client_notes.md is explicit that what the client implements in
-- C++ can take the process down from there, with pcall no protection. So the window is not drawn
-- at that moment: the first server tick in game draws it, and the observer takes itself off again.
function Craft:firstDraw()
	if not Craft.pending then return end
	local ok, inGame = pcall(isInGame)
	if not ok or not inGame then return end
	local okTick, tick = pcall(getDbProp, TICK)
	if not okTick or type(tick) ~= "number" or tick <= 0 then return end
	Craft.pending = false
	Craft:render()
end

-- Lune : un seul observateur du tic sur la fenetre principale, pour le premier dessin et pour la
-- recherche approfondie ; il se retire quand il n'a plus rien a faire.
local function watchTick(on)
	local w = win()
	if w == nil then return end
	pcall(removeOnDbChange, w, "@" .. TICK)
	if on then pcall(addOnDbChange, w, "@" .. TICK, "Craft:mainTick()") end
end

function Craft:mainTick()
	if Craft.pending then Craft:firstDraw() end
	if Craft.deep then Craft:deepStep() end
	if not Craft.pending and not Craft.deep then watchTick(false) end
end

-- La ligne sous les recettes : ou en est la recherche approfondie, et ce qu'elle a trouve.
function Craft.deepText()
	local job = Craft.deep
	if job then return mod:t("deep_running", math.floor((job.progress or 0) * 100)) end
	return Craft.deepNote or ""
end

-- Lance la recherche approfondie sur les recettes que Craft.search vient de trouver.
function Craft:startDeep(plan, want, balanced, filters, results)
	if coroutine == nil or results == nil or #results == 0 then return end
	local job = { plan = plan, want = want, balanced = balanced, filters = filters, top = TOP_RESULTS,
		seeds = results, progress = 0 }
	job.co = coroutine.create(Craft.deepWork)
	job.started = false
	Craft.deep = job
	watchTick(true)
end

-- Une tranche de la recherche approfondie, a chaque tic. Fenetre fermee : elle s'arrete, la
-- premiere liste reste.
function Craft:deepStep()
	local job = Craft.deep
	local w = win()
	if w == nil or not w.active then
		Craft.deep = nil
		return
	end
	local ok, err
	if job.started then
		ok, err = coroutine.resume(job.co)
	else
		job.started = true
		ok, err = coroutine.resume(job.co, job)
	end
	if Craft.deep ~= job then return end   -- une autre recherche a pris la place
	local group = content()
	if not ok then
		Craft.deep = nil
		Craft.deepNote = ""
		mod:say(mod:t("deep_failed", tostring(err)))
	elseif coroutine.status(job.co) == "dead" then
		Craft.deep = nil
		if job.better > 0 then
			-- La recette dans l'apercu reste celle qu'on regardait, si elle est encore dans la liste.
			local shown = Craft.shown and Craft.results and Craft.results[Craft.shown]
			local sig = shown and Craft.entrySig(shown)
			Craft.results = job.results
			Craft.shown = nil
			for i, entry in ipairs(job.results) do
				if sig and Craft.entrySig(entry) == sig then Craft.shown = i end
			end
			Craft.deepNote = mod:t("deep_better", job.better)
			Craft:render()
		else
			Craft.deepNote = mod:t("deep_none")
		end
	end
	if group then setText(group, "deep_text", Craft.deepText()) end
end

-- The pinned window's counts follow the inventories. Watching them directly would mean an observer
-- on each of the hundreds of SHEET and QUANTITY leaves (the bag alone is 500 slots, the animals
-- seven times that), and the client has no single call for "anything under INVENTORY changed" that
-- has been tried. So the window follows the server tick instead, which is the observer the Harvest
-- Tracker and Map Pins already use in game: every PIN_REFRESH_TICKS ticks, and only while the window
-- is open, it counts again. The scan is some 20,000 reads, far too many for one frame, so it is
-- spread over the ticks: PIN_READ_BUDGET reads each, the window keeps drawing from the last complete
-- snapshot, and when a pass finishes it replaces that snapshot and redraws. A closed window drops
-- the snapshot, so opening always starts from a fresh one.
function Craft:pinTick()
	local w = pinnedWindow()
	if w == nil or not w.active then
		Craft.pinLast, Craft.pinJob, Craft.lastSnap = nil, nil, nil
		return
	end
	local okIn, inGame = pcall(isInGame)
	if not okIn or not inGame then return end
	local okTick, tick = pcall(getDbProp, TICK)
	if not okTick or type(tick) ~= "number" or tick <= 0 then return end
	if Craft.pinJob == nil then
		if Craft.lastSnap == nil then
			Craft:renderPinned()   -- nothing drawn yet (restored open at login): the one full scan
			return
		end
		local last = Craft.pinLast
		if last and tick >= last and tick - last < PIN_REFRESH_TICKS then return end
		Craft.pinJob = newJob()
	end
	local job = Craft.pinJob
	if stepJob(job, PIN_READ_BUDGET) then
		Craft.snapshots = (Craft.snapshots or 0) + 1
		Craft.lastSnap = { counts = job.counts, reached = job.reached }
		Craft.pinJob, Craft.pinLast = nil, tick
		Craft:renderPinned()
	end
end

mod:onStart(function()
	local w = win()
	if w and w.active then
		Craft.pending = true
		watchTick(true)
	end
	-- The pinned window may not exist (the client has to restart for a window added by an update).
	-- A pinned window left open at login is drawn by its first tick in game, below.
	local pw = pinnedWindow()
	if pw then
		pcall(removeOnDbChange, pw, "@" .. TICK)
		pcall(addOnDbChange, pw, "@" .. TICK, "Craft:pinTick()")
	end
end)
