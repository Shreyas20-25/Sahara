import React, { useState, useEffect, useRef } from "react";
import axios from "axios";
import "./App.css";

const API_URL = "http://localhost:8000";

function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);
  const [activeTab, setActiveTab] = useState("chat");
  const [screeningAnswers, setScreeningAnswers] = useState({});
  const [connectionError, setConnectionError] = useState(false);

  // Generate session ID + welcome messages
  useEffect(() => {
    const newSessionId = "session_" + Math.random().toString(36).substr(2, 9);
    setSessionId(newSessionId);

    setMessages([
      {
        sender: "bot",
        text: "🌸 Hello! I'm Sahara, your mental health support companion.",
      },
      {
        sender: "bot",
        text: "You can share how you feel, or take a quick screening for personalized tips 💡",
      },
    ]);

    testBackendConnection();
  }, []);

  // Check backend
  const testBackendConnection = async () => {
    try {
      await axios.get(`${API_URL}/health`);
      setConnectionError(false);
    } catch (error) {
      setConnectionError(true);
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: "⚠️ Backend is not running. Please start it on port 8000.",
          isError: true,
        },
      ]);
    }
  };

  // Scroll chat down
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Send message
  const sendMessage = async (e) => {
    e.preventDefault();
    if (!input.trim() || isLoading || connectionError) return;

    const userMsg = { sender: "user", text: input };
    setMessages([...messages, userMsg]);
    setInput("");
    setIsLoading(true);

    try {
      const response = await axios.post(`${API_URL}/chat`, {
        message: input,
        session_id: sessionId,
      });

      setMessages((prev) => [...prev, { sender: "bot", text: response.data.response }]);

      if (response.data.recommendations?.length > 0) {
        response.data.recommendations.forEach((rec) =>
          setMessages((prev) => [...prev, { sender: "bot", text: `💡 ${rec}`, isSuggestion: true }])
        );
      }

      setConnectionError(false);
    } catch (error) {
      setConnectionError(true);
      setMessages((prev) => [
        ...prev,
        { sender: "bot", text: "❌ Connection issue. Start backend server.", isError: true },
      ]);
    }

    setIsLoading(false);
  };

  // Handle screening answers
  const handleScreeningAnswer = (questionId, optionIndex) => {
    setScreeningAnswers((prev) => ({
      ...prev,
      [questionId]: optionIndex,
    }));
  };

  // Submit screening
  const submitScreening = async () => {
    try {
      const phq9Responses = Object.entries(screeningAnswers)
        .filter(([key]) => key.startsWith("phq9_"))
        .map(([key, value]) => ({ question_id: parseInt(key.replace("phq9_", "")), option_index: value }));

      const gad7Responses = Object.entries(screeningAnswers)
        .filter(([key]) => key.startsWith("gad7_"))
        .map(([key, value]) => ({ question_id: parseInt(key.replace("gad7_", "")), option_index: value }));

      const ghq12Responses = Object.entries(screeningAnswers)
        .filter(([key]) => key.startsWith("ghq12_"))
        .map(([key, value]) => ({ question_id: parseInt(key.replace("ghq12_", "")), option_index: value }));

      const response = await axios.post(`${API_URL}/screening/submit`, {
        session_id: sessionId,
        phq9: phq9Responses,
        gad7: gad7Responses,
        ghq12: ghq12Responses,
      });

      setMessages((prev) => [
        ...prev,
        { sender: "bot", text: `✅ Screening complete. Risk level: ${response.data.overall_risk}` },
      ]);

      if (response.data.recommendations) {
        response.data.recommendations.forEach((rec) =>
          setMessages((prev) => [...prev, { sender: "bot", text: `💡 ${rec}`, isSuggestion: true }])
        );
      }

      setActiveTab("chat");
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        { sender: "bot", text: "❌ Failed to submit screening.", isError: true },
      ]);
    }
  };

  // Questionnaires
  const questionnaires = {
    PHQ9: [
      "Little interest or pleasure in doing things?",
      "Feeling down, depressed, or hopeless?",
      "Trouble falling or staying asleep, or sleeping too much?",
      "Feeling tired or having little energy?",
      "Poor appetite or overeating?",
      "Feeling bad about yourself?",
      "Trouble concentrating on things?",
      "Moving or speaking slowly / fidgety?",
      "Thoughts of being better off dead or self-harm?",
    ],
    GAD7: [
      "Feeling nervous, anxious, or on edge?",
      "Not being able to stop or control worrying?",
      "Worrying too much about different things?",
      "Trouble relaxing?",
      "Being so restless it’s hard to sit still?",
      "Becoming easily annoyed or irritable?",
      "Feeling afraid as if something awful might happen?",
    ],
    GHQ12: [
      "Been able to concentrate on whatever you’re doing?",
      "Lost much sleep over worry?",
      "Felt that you are playing a useful part?",
      "Felt capable of making decisions?",
      "Felt constantly under strain?",
      "Felt you could not overcome difficulties?",
      "Been able to enjoy normal activities?",
      "Been able to face problems?",
      "Felt unhappy or depressed?",
      "Lost confidence in yourself?",
      "Thought of yourself as worthless?",
      "Felt reasonably happy?",
    ],
  };

  const options = ["Not at all", "Several days", "More than half the days", "Nearly every day"];

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-green-50 to-purple-50 p-4 md:p-6">
      <div className="max-w-5xl mx-auto">
        <header className="text-center mb-8">
          <h1 className="text-3xl md:text-4xl font-bold text-indigo-700 mb-2">
            🌿 Sahara - Student Mental Health
          </h1>
          <p className="text-gray-600">Anonymous, AI-powered support for students</p>
        </header>

        <div className="flex flex-col md:flex-row gap-6">
          {/* Chat */}
          <div className="w-full md:w-2/3 bg-white rounded-xl shadow-lg p-6 border border-indigo-100">
            <h2 className="font-semibold text-lg mb-4 text-indigo-700">Chat with Sahara</h2>
            <div className="h-96 overflow-y-auto border border-gray-200 p-4 rounded-lg mb-4 bg-gradient-to-br from-white to-blue-50">
              {messages.map((m, idx) => (
                <div key={idx} className={`mb-3 ${m.sender === "user" ? "text-right" : "text-left"}`}>
                  <div
                    className={`inline-block px-4 py-2 rounded-lg max-w-xs md:max-w-md ${
                      m.sender === "user"
                        ? "bg-indigo-100 text-indigo-800"
                        : m.isSuggestion
                        ? "bg-green-100 text-green-800"
                        : m.isError
                        ? "bg-red-100 text-red-800"
                        : "bg-purple-100 text-purple-800"
                    }`}
                  >
                    {m.text}
                  </div>
                </div>
              ))}
              {isLoading && (
                <div className="text-left mb-3">
                  <div className="inline-block px-4 py-2 rounded-lg bg-indigo-50 text-indigo-700">
                    Thinking...
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
            <form onSubmit={sendMessage} className="flex">
              <input
                className="flex-grow border rounded-l-lg p-3 focus:outline-none focus:ring-2 focus:ring-indigo-300"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Type your message..."
                disabled={isLoading || connectionError}
              />
              <button
                type="submit"
                disabled={isLoading || connectionError}
                className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-r-lg disabled:opacity-50"
              >
                Send
              </button>
            </form>
          </div>

          {/* Sidebar */}
          <div className="w-full md:w-1/3">
            <div className="bg-white rounded-xl shadow-lg overflow-hidden border border-indigo-100">
              <div className="flex border-b">
                {["chat", "screening", "info"].map((tab) => (
                  <button
                    key={tab}
                    className={`flex-1 py-2 px-4 text-center font-medium ${
                      activeTab === tab
                        ? "bg-indigo-100 text-indigo-700"
                        : "text-gray-600 hover:bg-gray-50"
                    }`}
                    onClick={() => setActiveTab(tab)}
                  >
                    {tab === "chat" ? "Chat" : tab === "screening" ? "Screening" : "Resources"}
                  </button>
                ))}
              </div>

              <div className="p-4 max-h-96 overflow-y-auto">
                {activeTab === "screening" && (
                  <div>
                    <h3 className="font-semibold mb-3 text-indigo-700">Screening Assessments</h3>
                    <p className="text-sm text-gray-600 mb-4">
                      Answer honestly — your responses remain private.
                    </p>

                    {Object.entries(questionnaires).map(([key, questions]) => (
                      <div key={key} className="mb-6">
                        <h4 className="font-medium text-purple-700 mb-2">{key}</h4>
                        {questions.map((q, index) => (
                          <div key={index} className="mb-4 p-3 bg-gray-50 rounded-lg">
                            <p className="text-sm font-medium mb-2">{q}</p>
                            <div className="space-y-1">
                              {options.map((opt, optIndex) => (
                                <label key={optIndex} className="flex items-center">
                                  <input
                                    type="radio"
                                    name={`${key.toLowerCase()}_${index + 1}`}
                                    value={optIndex}
                                    onChange={() =>
                                      handleScreeningAnswer(`${key.toLowerCase()}_${index + 1}`, optIndex)
                                    }
                                    className="mr-2"
                                  />
                                  <span className="text-sm">{opt}</span>
                                </label>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>
                    ))}

                    <button
                      onClick={submitScreening}
                      className="w-full mt-2 bg-green-600 hover:bg-green-700 text-white py-2 px-4 rounded-lg disabled:opacity-50"
                    >
                      Submit Screening
                    </button>
                  </div>
                )}

                {activeTab === "info" && (
                  <div>
                    <h3 className="font-semibold mb-3 text-indigo-700">Resources</h3>
                    <div className="space-y-3 text-sm">
                      <div className="p-3 bg-blue-50 rounded-lg">
                        <h4 className="font-medium text-blue-800">Emergency</h4>
                        <p>Helpline: <strong>1-800-273-8255</strong></p>
                        <p>Text: HOME to 741741</p>
                      </div>
                      <div className="p-3 bg-green-50 rounded-lg">
                        <h4 className="font-medium text-green-800">Self-Care</h4>
                        <ul className="list-disc pl-5 space-y-1">
                          <li>Practice deep breathing</li>
                          <li>Take short breaks</li>
                          <li>Keep a routine sleep cycle</li>
                          <li>Talk to trusted friends</li>
                        </ul>
                      </div>
                      <div className="p-3 bg-purple-50 rounded-lg">
                        <h4 className="font-medium text-purple-800">About Sahara</h4>
                        <p>
                          Sahara blends AI support with validated mental health screenings to
                          provide private, stigma-free help for students.
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                {activeTab === "chat" && (
                  <div>
                    <h3 className="font-semibold mb-3 text-indigo-700">Chat Tips</h3>
                    <p className="text-sm text-gray-600 mb-2">You can ask about:</p>
                    <ul className="list-disc pl-5 text-sm">
                      <li>Academic pressure</li>
                      <li>Low motivation</li>
                      <li>Stress & anxiety</li>
                      <li>Concentration issues</li>
                      <li>Relationship concerns</li>
                    </ul>
                  </div>
                )}
              </div>
            </div>

            <div className="mt-4 bg-white rounded-xl shadow p-4 text-center text-xs text-gray-500">
              🌸 Your privacy is protected. All sessions are anonymous.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
