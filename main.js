document.addEventListener("DOMContentLoaded", () => {
    const navigationToggle = document.querySelector(".nav-toggle");
    const navigation = document.querySelector("#primary-navigation");

    if (navigationToggle && navigation) {
        navigationToggle.addEventListener("click", () => {
            const isExpanded = navigationToggle.getAttribute("aria-expanded") === "true";
            navigationToggle.setAttribute("aria-expanded", String(!isExpanded));
            navigation.classList.toggle("is-open", !isExpanded);
        });
    }

    document.querySelectorAll("[data-filter-target]").forEach((searchInput) => {
        const targetId = searchInput.getAttribute("data-filter-target");
        const selects = document.querySelectorAll(`[data-skill-options="${targetId}"]`);
        searchInput.addEventListener("input", () => {
            const query = searchInput.value.trim().toLocaleLowerCase();
            selects.forEach((select) => {
                Array.from(select.options).forEach((option) => {
                    option.hidden = query !== "" && !option.text.toLocaleLowerCase().includes(query);
                });
            });
        });
    });

    const profilePage = document.querySelector("[data-profile-page]");
    const catalogueDataElement = document.querySelector("#profile-catalogue-data");
    if (profilePage && catalogueDataElement) {
        const catalogueData = JSON.parse(catalogueDataElement.textContent);
        const normalizeValue = (value) => value.trim().replace(/\s+/g, " ").toLocaleLowerCase();
        const skillInput = profilePage.querySelector("[data-profile-skill-input]");
        const skillSuggestions = profilePage.querySelector("[data-profile-skill-suggestions]");
        const selectedSkills = profilePage.querySelector("[data-profile-selected-skills]");
        const skillStatus = profilePage.querySelector("[data-profile-skill-status]");
        const profileForm = profilePage.querySelector("[data-profile-form]");
        const roleInput = profilePage.querySelector("[data-profile-role-input]");
        const roleValue = profilePage.querySelector("[data-target-role]");
        const roleSuggestions = profilePage.querySelector("[data-profile-role-suggestions]");
        const categoryInput = profilePage.querySelector("[data-preferred-category]");
        let skillOptions = [];
        let roleOptions = [];
        let activeSkillOption = -1;
        let activeRoleOption = -1;
        const maxSkills = 20;

        const selectedSkillNames = () => Array.from(
            selectedSkills.querySelectorAll('input[name="profile_skills"]'),
            (input) => input.value,
        );

        const setSkillStatus = (message) => {
            skillStatus.textContent = message;
        };

        const addSkill = (rawSkill) => {
            const skill = rawSkill.trim().replace(/\s+/g, " ");
            if (!skill) return false;
            if (skill.length > 80) {
                setSkillStatus("Skills must be 80 characters or fewer.");
                return false;
            }
            const selected = selectedSkillNames();
            if (selected.some((value) => normalizeValue(value) === normalizeValue(skill))) {
                setSkillStatus(`${skill} is already selected.`);
                skillInput.focus();
                return false;
            }
            if (selected.length >= maxSkills) {
                setSkillStatus(`You can select up to ${maxSkills} skills.`);
                skillInput.focus();
                return false;
            }

            const canonicalSkill = catalogueData.skills.find(
                (value) => normalizeValue(value) === normalizeValue(skill),
            ) || skill;
            const chip = document.createElement("li");
            chip.className = "profile-skill-chip";
            chip.dataset.skillChip = "";
            const label = document.createElement("span");
            label.textContent = canonicalSkill;
            const hiddenInput = document.createElement("input");
            hiddenInput.type = "hidden";
            hiddenInput.name = "profile_skills";
            hiddenInput.value = canonicalSkill;
            const removeButton = document.createElement("button");
            removeButton.type = "button";
            removeButton.textContent = "×";
            removeButton.setAttribute("aria-label", `Remove ${canonicalSkill}`);
            removeButton.dataset.removeSkill = "";
            chip.append(label, hiddenInput, removeButton);
            selectedSkills.append(chip);
            skillInput.value = "";
            closeSkillSuggestions();
            setSkillStatus(`${canonicalSkill} added.`);
            skillInput.focus();
            return true;
        };

        function closeSkillSuggestions() {
            skillSuggestions.hidden = true;
            skillInput.setAttribute("aria-expanded", "false");
            skillInput.removeAttribute("aria-activedescendant");
            skillOptions = [];
            activeSkillOption = -1;
        }

        const setActiveOption = (optionsList, options, index, input) => {
            const boundedIndex = Math.max(0, Math.min(index, options.length - 1));
            options.forEach((option, optionIndex) => {
                option.element.setAttribute("aria-selected", String(optionIndex === boundedIndex));
            });
            input.setAttribute("aria-activedescendant", options[boundedIndex].element.id);
            options[boundedIndex].element.scrollIntoView({ block: "nearest" });
            return boundedIndex;
        };

        const renderSkillSuggestions = () => {
            const query = skillInput.value.trim();
            skillSuggestions.replaceChildren();
            skillOptions = [];
            activeSkillOption = -1;
            if (!query) {
                closeSkillSuggestions();
                setSkillStatus("");
                return;
            }

            const queryKey = normalizeValue(query);
            const selected = new Set(selectedSkillNames().map(normalizeValue));
            if (selected.has(queryKey)) {
                closeSkillSuggestions();
                setSkillStatus(`${query} is already selected.`);
                return;
            }
            const matchingCatalogue = catalogueData.skills.filter(
                (skill) => normalizeValue(skill).includes(queryKey),
            );
            const matches = matchingCatalogue.filter(
                (skill) => !selected.has(normalizeValue(skill)),
            ).slice(0, 8);

            if (!matches.length && matchingCatalogue.length && matchingCatalogue.every((skill) => selected.has(normalizeValue(skill)))) {
                setSkillStatus("That catalogue skill is already selected.");
            } else {
                setSkillStatus("");
            }

            const options = matches.map((skill) => ({ label: skill, value: skill, kind: "catalogue" }));
            const exactCatalogueMatch = catalogueData.skills.some(
                (skill) => normalizeValue(skill) === queryKey,
            );
            if (!matchingCatalogue.length && !selected.has(queryKey) && !exactCatalogueMatch) {
                options.push({ label: `Add custom skill “${query}”`, value: query, kind: "custom" });
            }
            if (!options.length) {
                closeSkillSuggestions();
                return;
            }

            options.forEach((option, index) => {
                const item = document.createElement("li");
                item.id = `profile-skill-option-${index}`;
                item.className = "profile-suggestion-option";
                item.setAttribute("role", "option");
                item.setAttribute("aria-selected", "false");
                item.dataset.optionIndex = String(index);
                const label = document.createElement("span");
                label.textContent = option.label;
                item.append(label);
                if (option.kind === "custom") {
                    item.classList.add("is-custom");
                    const note = document.createElement("small");
                    note.textContent = "Custom skill";
                    item.append(note);
                }
                skillSuggestions.append(item);
                skillOptions.push({ ...option, element: item });
            });
            skillSuggestions.hidden = false;
            skillInput.setAttribute("aria-expanded", "true");
            setSkillStatus(skillOptions.some((option) => option.kind === "custom") ? "This skill is not in the catalogue and will be added as a custom skill." : "");
        };

        const selectSkillOption = (index) => {
            const option = skillOptions[index];
            if (option) addSkill(option.value);
        };

        skillInput.addEventListener("input", renderSkillSuggestions);
        skillInput.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                closeSkillSuggestions();
                return;
            }
            if (event.key === "ArrowDown" && skillOptions.length) {
                event.preventDefault();
                activeSkillOption = setActiveOption(skillSuggestions, skillOptions, activeSkillOption + 1, skillInput);
            } else if (event.key === "ArrowUp" && skillOptions.length) {
                event.preventDefault();
                activeSkillOption = setActiveOption(skillSuggestions, skillOptions, activeSkillOption < 0 ? 0 : activeSkillOption - 1, skillInput);
            } else if (event.key === "Enter" && skillOptions.length) {
                event.preventDefault();
                selectSkillOption(activeSkillOption < 0 ? 0 : activeSkillOption);
            }
        });
        skillSuggestions.addEventListener("mousemove", (event) => {
            const optionElement = event.target.closest("[data-option-index]");
            if (optionElement) {
                activeSkillOption = setActiveOption(
                    skillSuggestions,
                    skillOptions,
                    Number(optionElement.dataset.optionIndex),
                    skillInput,
                );
            }
        });
        skillSuggestions.addEventListener("mousedown", (event) => event.preventDefault());
        skillSuggestions.addEventListener("click", (event) => {
            const optionElement = event.target.closest("[data-option-index]");
            if (optionElement) selectSkillOption(Number(optionElement.dataset.optionIndex));
        });
        selectedSkills.addEventListener("click", (event) => {
            const removeButton = event.target.closest("[data-remove-skill]");
            if (removeButton) {
                const skill = removeButton.closest("[data-skill-chip]").querySelector("input").value;
                removeButton.closest("[data-skill-chip]").remove();
                setSkillStatus(`${skill} removed.`);
                skillInput.focus();
            }
        });

        if (roleInput && roleValue && roleSuggestions) {
            const closeRoleSuggestions = () => {
                roleSuggestions.hidden = true;
                roleInput.setAttribute("aria-expanded", "false");
                roleInput.removeAttribute("aria-activedescendant");
                roleOptions = [];
                activeRoleOption = -1;
            };
            const renderRoleSuggestions = () => {
                const query = roleInput.value.trim().toLocaleLowerCase();
                roleSuggestions.replaceChildren();
                roleOptions = [];
                activeRoleOption = -1;
                if (!query) {
                    roleValue.value = "";
                    closeRoleSuggestions();
                    return;
                }
                roleValue.value = "";
                roleOptions = catalogueData.roles.filter((role) => (
                    `${role.title} ${role.category}`.toLocaleLowerCase().includes(query)
                )).slice(0, 8).map((role, index) => {
                    const item = document.createElement("li");
                    item.id = `profile-role-option-${index}`;
                    item.className = "profile-suggestion-option";
                    item.setAttribute("role", "option");
                    item.setAttribute("aria-selected", "false");
                    item.dataset.optionIndex = String(index);
                    const title = document.createElement("span");
                    title.textContent = role.title;
                    const category = document.createElement("small");
                    category.textContent = role.category;
                    item.append(title, category);
                    roleSuggestions.append(item);
                    return { ...role, element: item };
                });
                roleSuggestions.hidden = !roleOptions.length;
                roleInput.setAttribute("aria-expanded", String(roleOptions.length > 0));
            };
            const selectRoleOption = (index) => {
                const role = roleOptions[index];
                if (!role) return;
                roleValue.value = role.role_id;
                roleInput.value = role.title;
                closeRoleSuggestions();
            };
            roleInput.addEventListener("input", renderRoleSuggestions);
            roleInput.addEventListener("keydown", (event) => {
                if (event.key === "Escape") {
                    closeRoleSuggestions();
                } else if (event.key === "ArrowDown" && roleOptions.length) {
                    event.preventDefault();
                    activeRoleOption = setActiveOption(roleSuggestions, roleOptions, activeRoleOption + 1, roleInput);
                } else if (event.key === "ArrowUp" && roleOptions.length) {
                    event.preventDefault();
                    activeRoleOption = setActiveOption(roleSuggestions, roleOptions, activeRoleOption < 0 ? 0 : activeRoleOption - 1, roleInput);
                } else if (event.key === "Enter" && roleOptions.length) {
                    event.preventDefault();
                    selectRoleOption(activeRoleOption < 0 ? 0 : activeRoleOption);
                }
            });
            roleSuggestions.addEventListener("mousemove", (event) => {
                const optionElement = event.target.closest("[data-option-index]");
                if (optionElement) {
                    activeRoleOption = setActiveOption(
                        roleSuggestions,
                        roleOptions,
                        Number(optionElement.dataset.optionIndex),
                        roleInput,
                    );
                }
            });
            roleSuggestions.addEventListener("mousedown", (event) => event.preventDefault());
            roleSuggestions.addEventListener("click", (event) => {
                const optionElement = event.target.closest("[data-option-index]");
                if (optionElement) selectRoleOption(Number(optionElement.dataset.optionIndex));
            });
        }

        if (categoryInput) {
            profilePage.querySelectorAll("[data-category-value]").forEach((button) => {
                button.addEventListener("click", () => {
                    const selected = categoryInput.value === button.dataset.categoryValue;
                    categoryInput.value = selected ? "" : button.dataset.categoryValue;
                    profilePage.querySelectorAll("[data-category-value]").forEach((categoryButton) => {
                        const isSelected = categoryButton.dataset.categoryValue === categoryInput.value;
                        categoryButton.classList.toggle("is-selected", isSelected);
                        categoryButton.setAttribute("aria-pressed", String(isSelected));
                    });
                });
            });
        }

        profileForm.addEventListener("submit", (event) => {
            const pendingSkill = skillInput.value.trim();
            if (pendingSkill) {
                const queryKey = normalizeValue(pendingSkill);
                const exactCatalogueSkill = catalogueData.skills.find(
                    (skill) => normalizeValue(skill) === queryKey,
                );
                if (exactCatalogueSkill) {
                    const added = addSkill(exactCatalogueSkill);
                    if (!added && selectedSkillNames().length >= maxSkills
                        && !selectedSkillNames().some((value) => normalizeValue(value) === queryKey)) {
                        event.preventDefault();
                        return;
                    }
                } else if (!skillOptions.length) {
                    const added = addSkill(pendingSkill);
                    if (!added && selectedSkillNames().length >= maxSkills
                        && !selectedSkillNames().some((value) => normalizeValue(value) === queryKey)) {
                        event.preventDefault();
                        return;
                    }
                } else {
                    event.preventDefault();
                    setSkillStatus("Choose a catalogue suggestion or add the custom skill before continuing.");
                    skillInput.focus();
                    return;
                }
            }
            if (selectedSkillNames().length > maxSkills) {
                event.preventDefault();
                setSkillStatus(`You can select up to ${maxSkills} skills.`);
                skillInput.focus();
            }
        });
    }

    const skillGapPage = document.querySelector("[data-skill-gap-page]");
    const gapCatalogueElement = document.querySelector("#gap-catalogue-data");
    if (skillGapPage && gapCatalogueElement) {
        const catalogueData = JSON.parse(gapCatalogueElement.textContent);
        const normalizeValue = (value) => value.trim().replace(/\s+/g, " ").toLocaleLowerCase();
        const form = skillGapPage.querySelector("[data-gap-form]");
        const roleInput = skillGapPage.querySelector("[data-gap-role-input]");
        const roleValue = skillGapPage.querySelector("[data-gap-role-value]");
        const roleSuggestions = skillGapPage.querySelector("[data-gap-role-suggestions]");
        const skillInput = skillGapPage.querySelector("[data-gap-skill-input]");
        const skillSuggestions = skillGapPage.querySelector("[data-gap-skill-suggestions]");
        const selectedSkills = skillGapPage.querySelector("[data-gap-selected-skills]");
        const skillStatus = skillGapPage.querySelector("[data-gap-skill-status]");
        let roleOptions = [];
        let skillOptions = [];
        let activeRoleOption = -1;
        let activeSkillOption = -1;
        const maxSkills = 50;

        const selectedSkillNames = () => Array.from(
            selectedSkills.querySelectorAll('input[name="gap_skills"]'),
            (input) => input.value,
        );
        const setSkillStatus = (message) => { skillStatus.textContent = message; };

        const closeSuggestions = (input, list, type) => {
            list.hidden = true;
            input.setAttribute("aria-expanded", "false");
            input.removeAttribute("aria-activedescendant");
            if (type === "roles") {
                roleOptions = [];
                activeRoleOption = -1;
            } else {
                skillOptions = [];
                activeSkillOption = -1;
            }
        };

        const setActiveGapOption = (options, index, input) => {
            const boundedIndex = Math.max(0, Math.min(index, options.length - 1));
            options.forEach((option, optionIndex) => {
                option.element.setAttribute("aria-selected", String(optionIndex === boundedIndex));
            });
            input.setAttribute("aria-activedescendant", options[boundedIndex].element.id);
            options[boundedIndex].element.scrollIntoView({ block: "nearest" });
            return boundedIndex;
        };

        const addGapSkill = (rawSkill) => {
            const skill = rawSkill.trim().replace(/\s+/g, " ");
            if (!skill) return false;
            if (skill.length > 80) {
                setSkillStatus("Skills must be 80 characters or fewer.");
                return false;
            }
            const selected = selectedSkillNames();
            if (selected.some((value) => normalizeValue(value) === normalizeValue(skill))) {
                setSkillStatus(`${skill} is already selected.`);
                skillInput.focus();
                return false;
            }
            if (selected.length >= maxSkills) {
                setSkillStatus(`You can add up to ${maxSkills} skills.`);
                skillInput.focus();
                return false;
            }
            const displayName = catalogueData.skills.find(
                (value) => normalizeValue(value) === normalizeValue(skill),
            ) || skill;
            const chip = document.createElement("li");
            chip.className = "gap-skill-chip";
            chip.dataset.gapSkillChip = "";
            const label = document.createElement("span");
            label.textContent = displayName;
            const hiddenInput = document.createElement("input");
            hiddenInput.type = "hidden";
            hiddenInput.name = "gap_skills";
            hiddenInput.value = displayName;
            const removeButton = document.createElement("button");
            removeButton.type = "button";
            removeButton.textContent = "×";
            removeButton.setAttribute("aria-label", `Remove ${displayName}`);
            removeButton.dataset.gapRemoveSkill = "";
            chip.append(label, hiddenInput, removeButton);
            selectedSkills.append(chip);
            skillInput.value = "";
            closeSuggestions(skillInput, skillSuggestions, "skills");
            setSkillStatus(`${displayName} added.`);
            skillInput.focus();
            return true;
        };

        const renderGapOptions = (items, list, type) => {
            list.replaceChildren();
            const renderedOptions = [];
            items.forEach((option, index) => {
                const item = document.createElement("li");
                item.id = `gap-${type === "roles" ? "role" : "skill"}-option-${index}`;
                item.className = "gap-suggestion-option";
                item.setAttribute("role", "option");
                item.setAttribute("aria-selected", "false");
                item.dataset.optionIndex = String(index);
                const name = document.createElement("span");
                name.textContent = option.label;
                item.append(name);
                if (option.detail) {
                    const detail = document.createElement("small");
                    detail.textContent = option.detail;
                    item.append(detail);
                }
                if (option.kind === "custom") {
                    item.classList.add("is-custom");
                    const detail = document.createElement("small");
                    detail.textContent = "Custom skill";
                    item.append(detail);
                }
                list.append(item);
                renderedOptions.push({ ...option, element: item });
            });
            return renderedOptions;
        };

        const renderRoleSuggestions = () => {
            const query = roleInput.value.trim().toLocaleLowerCase();
            roleSuggestions.replaceChildren();
            roleOptions = [];
            activeRoleOption = -1;
            roleValue.value = "";
            if (!query) {
                closeSuggestions(roleInput, roleSuggestions, "roles");
                return;
            }
            const matches = catalogueData.roles.filter((role) => (
                `${role.title} ${role.category}`.toLocaleLowerCase().includes(query)
            )).slice(0, 8);
            const options = matches.map((role) => ({
                label: role.title,
                detail: role.category,
                value: role.role_id,
                kind: "role",
            }));
            if (!options.length) {
                closeSuggestions(roleInput, roleSuggestions, "roles");
                return;
            }
            roleOptions = renderGapOptions(options, roleSuggestions, "roles");
            roleSuggestions.hidden = false;
            roleInput.setAttribute("aria-expanded", "true");
        };

        const selectRole = (index) => {
            const role = roleOptions[index];
            if (!role) return;
            roleValue.value = role.value;
            roleInput.value = role.label;
            closeSuggestions(roleInput, roleSuggestions, "roles");
        };

        const renderSkillSuggestions = () => {
            const query = skillInput.value.trim();
            skillSuggestions.replaceChildren();
            skillOptions = [];
            activeSkillOption = -1;
            if (!query) {
                closeSuggestions(skillInput, skillSuggestions, "skills");
                setSkillStatus("");
                return;
            }
            const queryKey = normalizeValue(query);
            const selected = new Set(selectedSkillNames().map(normalizeValue));
            if (selected.has(queryKey)) {
                closeSuggestions(skillInput, skillSuggestions, "skills");
                setSkillStatus(`${query} is already selected.`);
                return;
            }
            const matches = catalogueData.skills.filter(
                (skill) => normalizeValue(skill).includes(queryKey),
            ).filter((skill) => !selected.has(normalizeValue(skill))).slice(0, 8);
            const options = matches.map((skill) => ({
                label: skill,
                value: skill,
                kind: "catalogue",
            }));
            if (!matches.length) {
                options.push({
                    label: `Add custom skill “${query}”`,
                    value: query,
                    kind: "custom",
                });
            }
            skillOptions = renderGapOptions(options, skillSuggestions, "skills");
            skillSuggestions.hidden = false;
            skillInput.setAttribute("aria-expanded", "true");
            setSkillStatus(skillOptions.some((option) => option.kind === "custom")
                ? "This skill is not in the catalogue and will be added as a custom skill."
                : "");
        };

        const selectGapSkill = (index) => {
            const option = skillOptions[index];
            if (option) addGapSkill(option.value);
        };

        roleInput.addEventListener("input", renderRoleSuggestions);
        roleInput.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                closeSuggestions(roleInput, roleSuggestions, "roles");
            } else if (event.key === "ArrowDown" && roleOptions.length) {
                event.preventDefault();
                activeRoleOption = setActiveGapOption(roleOptions, activeRoleOption + 1, roleInput);
            } else if (event.key === "ArrowUp" && roleOptions.length) {
                event.preventDefault();
                activeRoleOption = setActiveGapOption(roleOptions, activeRoleOption < 0 ? 0 : activeRoleOption - 1, roleInput);
            } else if (event.key === "Enter" && roleOptions.length) {
                event.preventDefault();
                selectRole(activeRoleOption < 0 ? 0 : activeRoleOption);
            }
        });
        skillInput.addEventListener("input", renderSkillSuggestions);
        skillInput.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                closeSuggestions(skillInput, skillSuggestions, "skills");
            } else if (event.key === "ArrowDown" && skillOptions.length) {
                event.preventDefault();
                activeSkillOption = setActiveGapOption(skillOptions, activeSkillOption + 1, skillInput);
            } else if (event.key === "ArrowUp" && skillOptions.length) {
                event.preventDefault();
                activeSkillOption = setActiveGapOption(skillOptions, activeSkillOption < 0 ? 0 : activeSkillOption - 1, skillInput);
            } else if (event.key === "Enter" && skillOptions.length) {
                event.preventDefault();
                selectGapSkill(activeSkillOption < 0 ? 0 : activeSkillOption);
            }
        });

        for (const [input, list, type] of [
            [roleInput, roleSuggestions, "roles"],
            [skillInput, skillSuggestions, "skills"],
        ]) {
            list.addEventListener("mousemove", (event) => {
                const element = event.target.closest("[data-option-index]");
                const options = type === "roles" ? roleOptions : skillOptions;
                if (element && options.length) {
                    const activeIndex = setActiveGapOption(options, Number(element.dataset.optionIndex), input);
                    if (type === "roles") activeRoleOption = activeIndex;
                    else activeSkillOption = activeIndex;
                }
            });
            list.addEventListener("mousedown", (event) => event.preventDefault());
            list.addEventListener("click", (event) => {
                const element = event.target.closest("[data-option-index]");
                if (!element) return;
                if (type === "roles") selectRole(Number(element.dataset.optionIndex));
                else selectGapSkill(Number(element.dataset.optionIndex));
            });
        }

        selectedSkills.addEventListener("click", (event) => {
            const button = event.target.closest("[data-gap-remove-skill]");
            if (button) {
                const chip = button.closest("[data-gap-skill-chip]");
                const name = chip.querySelector('input[name="gap_skills"]').value;
                chip.remove();
                setSkillStatus(`${name} removed.`);
                skillInput.focus();
            }
        });

        form.addEventListener("submit", (event) => {
            const pendingSkill = skillInput.value.trim();
            if (pendingSkill) {
                const key = normalizeValue(pendingSkill);
                const exactCatalogueMatch = catalogueData.skills.find(
                    (skill) => normalizeValue(skill) === key,
                );
                const added = addGapSkill(exactCatalogueMatch || pendingSkill);
                if (!added && !selectedSkillNames().some((skill) => normalizeValue(skill) === key)) {
                    event.preventDefault();
                    return;
                }
            }
            if (!roleValue.value) {
                event.preventDefault();
                roleInput.setCustomValidity("Choose a target IT role from the suggestions.");
                roleInput.reportValidity();
                roleInput.addEventListener("input", () => roleInput.setCustomValidity(""), { once: true });
                roleInput.focus();
                return;
            }
            if (!selectedSkillNames().length) {
                event.preventDefault();
                skillInput.setCustomValidity("Add at least one current skill to analyze your skill gap.");
                skillInput.reportValidity();
                skillInput.addEventListener("input", () => skillInput.setCustomValidity(""), { once: true });
                skillInput.focus();
            }
        });
    }

    const chatForm = document.querySelector("[data-chat-form]");
    const chatInput = document.querySelector("[data-chat-input]");
    const chatLog = document.querySelector("[data-chat-log]");
    const chatError = document.querySelector("[data-chat-error]");
    const sendButton = document.querySelector("[data-send-button]");
    const newChatButton = document.querySelector("[data-new-chat]");

    const addChatMessage = (role, content, className = "") => {
        const message = document.createElement("article");
        message.className = `chat-message chat-${role}${className ? ` ${className}` : ""}`;
        const speaker = document.createElement("span");
        speaker.className = "chat-speaker";
        speaker.textContent = role === "user" ? "You" : "Career Assistant";
        const text = document.createElement("p");
        text.textContent = content;
        message.append(speaker, text);
        chatLog.append(message);
        chatLog.scrollTop = chatLog.scrollHeight;
        return message;
    };

    const showChatError = (message) => {
        chatError.textContent = message;
        chatError.hidden = false;
    };

    const readResponsePayload = async (response) => {
        try {
            return await response.json();
        } catch (_error) {
            return null;
        }
    };

    if (chatForm && chatInput && chatLog && chatError && sendButton) {
        chatForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const message = chatInput.value.trim();
            if (!message || sendButton.disabled) return;

            chatError.hidden = true;
            chatInput.value = "";
            addChatMessage("user", message);
            const waiting = addChatMessage("assistant", "Thinking…", "chat-thinking");
            sendButton.disabled = true;
            chatInput.disabled = true;

            try {
                const response = await fetch("/api/assistant/chat", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ message }),
                });
                const payload = await readResponsePayload(response);
                waiting.remove();
                if (!response.ok) {
                    showChatError(
                        typeof payload?.error === "string"
                            ? payload.error
                            : `The assistant request failed (HTTP ${response.status}). Please try again.`,
                    );
                    return;
                }
                if (typeof payload?.reply !== "string" || !payload.reply.trim()) {
                    showChatError("The assistant returned an invalid response. Please try again.");
                    return;
                }
                addChatMessage("assistant", payload.reply);
            } catch (_error) {
                waiting.remove();
                showChatError("Could not reach the Flask application. Check that the web app is running and try again.");
            } finally {
                sendButton.disabled = false;
                chatInput.disabled = false;
                chatInput.focus();
            }
        });

        chatInput.addEventListener("keydown", (event) => {
            if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                chatForm.requestSubmit();
            }
        });

        document.querySelectorAll("[data-suggestion]").forEach((button) => {
            button.addEventListener("click", () => {
                chatInput.value = button.dataset.suggestion || "";
                chatInput.focus();
            });
        });
    }

    if (newChatButton && chatLog && chatError && sendButton && chatInput) {
        newChatButton.addEventListener("click", async () => {
            newChatButton.disabled = true;
            chatError.hidden = true;
            try {
                const response = await fetch("/api/assistant/new", { method: "POST" });
                const payload = await readResponsePayload(response);
                if (!response.ok) {
                    showChatError(
                        typeof payload?.error === "string"
                            ? payload.error
                            : `Could not start a new conversation (HTTP ${response.status}).`,
                    );
                    return;
                }
                chatLog.replaceChildren();
                addChatMessage(
                    "assistant",
                    "Hi! I can help you explore IT careers, understand role skills, review your skill gaps, or plan what to learn next. What are you working toward?",
                    "welcome-message",
                );
                chatInput.value = "";
            } catch (_error) {
                showChatError("Could not start a new conversation. Check that the web app is running.");
            } finally {
                newChatButton.disabled = false;
            }
        });
    }

    const resumeForm = document.querySelector("[data-resume-form]");
    if (resumeForm) {
        resumeForm.addEventListener("submit", () => {
            if (resumeForm.dataset.submitting === "true") return;
            resumeForm.dataset.submitting = "true";
            const submitButton = resumeForm.querySelector("[data-resume-submit]");
            const progress = resumeForm.querySelector("[data-resume-progress]");
            if (submitButton) submitButton.disabled = true;
            if (progress) progress.hidden = false;
        });
    }

    const resumeReport = document.querySelector("[data-resume-report]");
    if (resumeReport) {
        const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        resumeReport.scrollIntoView({
            behavior: reducedMotion ? "auto" : "smooth",
            block: "start",
        });
    }

    const gapResults = document.querySelector("[data-gap-results]");
    if (gapResults) {
        const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        gapResults.scrollIntoView({
            behavior: reducedMotion ? "auto" : "smooth",
            block: "start",
        });
    }
});
